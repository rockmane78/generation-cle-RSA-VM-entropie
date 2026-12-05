/*
 * rsagen.c - génération de clés RSA en boucle dans UN SEUL processus,
 * lié statiquement à OpenSSL 1.0.2u (/opt/openssl-1.0.2).
 *
 * Écrit uniquement les modules n (hexadécimal) et des métadonnées de campagne.
 * Ni p, ni q, ni clé privée ne sont écrits.
 *
 * Usage : rsagen -c CAS -b 256,512,1024 -n N -o fichier [-m miroir]
 *   -c  cas : A (ancien témoin, 4 graines), A-graines (témoin principal, 1 graine par
 *       processus), B-initramfs (début de boot, init-top), B-systemd (premier service
 *       systemd possible, même boot que B-initramfs)
 *   -b  tailles en bits, séparées par des virgules (ordre respecté)
 *   -n  nombre de clés par taille
 *   -o  fichier de sortie (créé ; échec s'il existe déjà)
 *   -m  miroir facultatif (ex. /dev/ttyS0) : chaque ligne y est recopiée au moment où elle
 *       est écrite, préfixée par « RSAG <cas> <pid> »
 *
 * Format de sortie :
 *   # cle=valeur          (en-tête et pied : métadonnées)
 *   K <bits> <n_hex>      (une ligne par clé conforme)
 *
 * Unité statistique : OpenSSL 1.0.2u lit 32 octets dans /dev/urandom UNE seule fois par
 * processus (RAND_poll, au premier besoin) ; toutes les clés d'un processus découlent de
 * cette graine. On déclenche ce moment explicitement avec RAND_status() pour le situer.
 * Aucun RAND_load_file / ~/.rnd.
 */
#define _GNU_SOURCE
#define RSAGEN_VERSION "rsagen-5"
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/random.h>
#include <sys/utsname.h>

#include <openssl/bn.h>
#include <openssl/crypto.h>
#include <openssl/opensslv.h>
#include <openssl/rand.h>
#include <openssl/rsa.h>

#define MAX_SIZES 8

static FILE *g_out = NULL;
static int g_mirror = -1;
static const char *g_cas = "?";

/* Écrit une ligne dans le fichier de sortie et, si demandé, sur le miroir (console série). */
static void emit(const char *fmt, ...)
{
    char line[8192];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(line, sizeof(line), fmt, ap);
    va_end(ap);
    fputs(line, g_out);
    if (g_mirror >= 0) {
        /* une écriture par ligne, chaque ligne préfixée (le format peut contenir plusieurs \n) */
        char *p = line;
        while (*p != '\0') {
            char *nl = strchr(p, '\n');
            size_t len = nl ? (size_t)(nl - p + 1) : strlen(p);
            char buf[8400];
            int n = snprintf(buf, sizeof(buf), "RSAG %s %ld %.*s", g_cas, (long)getpid(), (int)len, p);
            if (n > 0) {
                ssize_t w = write(g_mirror, buf, (size_t)(n < (int)sizeof(buf) ? n : (int)sizeof(buf) - 1));
                (void)w;
            }
            p += len;
        }
    }
}

static double now_clock(clockid_t id)
{
    struct timespec ts;
    clock_gettime(id, &ts);
    return ts.tv_sec + ts.tv_nsec / 1e9;
}

/* État du CRNG sans attendre ni le perturber (EAGAIN si pas prêt). */
static const char *crng_state(void)
{
    unsigned char b;
    ssize_t r = getrandom(&b, 1, GRND_NONBLOCK);
    if (r == 1)
        return "pret";
    if (r < 0 && errno == EAGAIN)
        return "pas_pret(EAGAIN)";
    return "erreur";
}

/* Lit la première ligne d'un fichier (sans le \n). */
static void read_line(const char *path, char *buf, size_t len)
{
    FILE *f = fopen(path, "r");
    buf[0] = '\0';
    if (f == NULL) {
        snprintf(buf, len, "erreur(%s)", strerror(errno));
        return;
    }
    if (fgets(buf, (int)len, f) != NULL)
        buf[strcspn(buf, "\n")] = '\0';
    fclose(f);
}

/*
 * Parcourt le tampon du noyau via /dev/kmsg (nécessite root).
 * - crng_ts : horodatage (s) de « random: crng init done », -1 si absent
 * - unseeded : nombre de messages « uninitialized urandom read »
 * Retourne 0, ou -errno si /dev/kmsg est illisible.
 */
static int scan_kmsg(double *crng_ts, int *unseeded, const char *tag)
{
    char rec[8192];
    int fd = open("/dev/kmsg", O_RDONLY | O_NONBLOCK);
    *crng_ts = -1.0;
    *unseeded = 0;
    if (fd < 0)
        return -errno;
    for (;;) {
        ssize_t r = read(fd, rec, sizeof(rec) - 1);
        if (r < 0) {
            if (errno == EPIPE) /* enregistrement écrasé : on continue */
                continue;
            break;              /* EAGAIN : fin du tampon */
        }
        rec[r] = '\0';
        /* format : prio,seq,ts_usec,flags;message */
        char *msg = strchr(rec, ';');
        if (msg == NULL)
            continue;
        msg++;
        msg[strcspn(msg, "\n")] = '\0';
        unsigned long long usec = 0, seq;
        int prio;
        if (sscanf(rec, "%d,%llu,%llu", &prio, &seq, &usec) != 3)
            continue;
        if (strstr(msg, "crng init done") != NULL && *crng_ts < 0)
            *crng_ts = usec / 1e6;
        if (strstr(msg, "uninitialized urandom read") != NULL) {
            (*unseeded)++;
            if (tag != NULL)
                emit("# %s_kmsg_unseeded=[%.6f] %s\n", tag, usec / 1e6, msg);
        }
    }
    close(fd);
    return 0;
}

static void write_kmsg_meta(const char *tag)
{
    double crng_ts;
    int unseeded;
    int rc = scan_kmsg(&crng_ts, &unseeded, tag);
    if (rc < 0) {
        emit("# %s_crng_init_done=inconnu(/dev/kmsg: %s)\n", tag, strerror(-rc));
        return;
    }
    if (crng_ts >= 0)
        emit("# %s_crng_init_done=oui\n# %s_crng_init_done_ts=%.6f\n", tag, tag, crng_ts);
    else
        emit("# %s_crng_init_done=non\n", tag);
    emit("# %s_kmsg_unseeded_count=%d\n", tag, unseeded);
}

static void write_common_meta(const char *tag)
{
    char buf[256];
    read_line("/proc/uptime", buf, sizeof(buf));
    emit("# %s_proc_uptime=%s\n", tag, buf);
    emit("# %s_boottime=%.6f\n", tag, now_clock(CLOCK_BOOTTIME));
    emit("# %s_realtime=%.6f\n", tag, now_clock(CLOCK_REALTIME));
    read_line("/proc/sys/kernel/random/entropy_avail", buf, sizeof(buf));
    emit("# %s_entropy_avail=%s\n", tag, buf);
    emit("# %s_getrandom_nonblock=%s\n", tag, crng_state());
    write_kmsg_meta(tag);
}

static void usage(const char *p)
{
    fprintf(stderr, "usage : %s -c A|A-graines|B-initramfs|B-systemd -b 256,512,1024 -n N -o fichier [-m miroir]\n", p);
    exit(2);
}

int main(int argc, char **argv)
{
    const char *cas = NULL, *sizes_arg = NULL, *outpath = NULL, *mirror = NULL;
    long nkeys = -1;
    int sizes[MAX_SIZES], nsizes = 0, opt;

    while ((opt = getopt(argc, argv, "c:b:n:o:m:")) != -1) {
        switch (opt) {
        case 'c': cas = optarg; break;
        case 'b': sizes_arg = optarg; break;
        case 'n': nkeys = strtol(optarg, NULL, 10); break;
        case 'o': outpath = optarg; break;
        case 'm': mirror = optarg; break;
        default: usage(argv[0]);
        }
    }
    if (cas == NULL || sizes_arg == NULL || outpath == NULL || nkeys < 1
        || (strcmp(cas, "A") != 0 && strcmp(cas, "A-graines") != 0
            && strcmp(cas, "B-initramfs") != 0 && strcmp(cas, "B-systemd") != 0))
        usage(argv[0]);
    g_cas = cas;

    char *dup = strdup(sizes_arg), *tok, *save = NULL;
    for (tok = strtok_r(dup, ",", &save); tok != NULL && nsizes < MAX_SIZES;
         tok = strtok_r(NULL, ",", &save)) {
        int b = atoi(tok);
        if (b < 128 || b > 16384) {
            fprintf(stderr, "taille invalide : %s\n", tok);
            return 2;
        }
        sizes[nsizes++] = b;
    }
    free(dup);
    if (nsizes == 0)
        usage(argv[0]);

    /* O_EXCL : ne jamais écraser un fichier de résultats existant */
    int ofd = open(outpath, O_WRONLY | O_CREAT | O_EXCL, 0644);
    if (ofd < 0) {
        fprintf(stderr, "ouverture %s : %s\n", outpath, strerror(errno));
        return 1;
    }
    g_out = fdopen(ofd, "w");
    if (mirror != NULL)
        g_mirror = open(mirror, O_WRONLY | O_NOCTTY); /* échec toléré : pas de miroir */

    struct utsname u;
    uname(&u);
    char buf[256];

    emit("# format=%s\n", RSAGEN_VERSION);
    emit("# cas=%s\n", cas);
    read_line("/proc/sys/kernel/random/boot_id", buf, sizeof(buf));
    emit("# boot_id=%s\n", buf);
    emit("# pid=%ld\n", (long)getpid());
    emit("# openssl_header=%s\n", OPENSSL_VERSION_TEXT);
    emit("# openssl_lib=%s\n", SSLeay_version(SSLEAY_VERSION));
    emit("# kernel=%s %s %s\n", u.sysname, u.release, u.version);
    read_line("/proc/cmdline", buf, sizeof(buf));
    emit("# cmdline=%s\n", buf);
    emit("# sizes=%s\n# keys_per_size=%ld\n", sizes_arg, nkeys);
    emit("# mirror=%s\n", mirror == NULL ? "aucun" : (g_mirror >= 0 ? mirror : "echec_ouverture"));
    write_common_meta("start");

    /*
     * Moment exact de l'ensemencement : RAND_status() -> RAND_poll() -> /dev/urandom.
     * L'horloge de la VM n'étant pas fiable sous Hyper-V, la position de la graine par
     * rapport à « crng init done » est établie SANS horloge : on relit /dev/kmsg et on teste
     * getrandom(GRND_NONBLOCK) juste avant et juste après la lecture de /dev/urandom.
     *   seed_vs_crng=apres_init : le message était déjà présent avant la lecture
     *   seed_vs_crng=avant_init : le message est toujours absent après la lecture
     *   seed_vs_crng=pendant    : apparu entre les deux relectures (la lecture a attendu)
     */
    double crng_b, crng_a;
    int unseeded_b, unseeded_a;
    const char *gr_b = crng_state();
    int rc_b = scan_kmsg(&crng_b, &unseeded_b, NULL);
    emit("# seed_debut_lecture getrandom_nonblock=%s\n", gr_b);
    fflush(g_out);
    double seed_before = now_clock(CLOCK_BOOTTIME);
    double seed_real = now_clock(CLOCK_REALTIME);
    int status = RAND_status();
    double seed_after = now_clock(CLOCK_BOOTTIME);
    int rc_a = scan_kmsg(&crng_a, &unseeded_a, NULL);
    const char *gr_a = crng_state();
    emit("# seed_getrandom_before=%s\n# seed_getrandom_after=%s\n", gr_b, gr_a);
    emit("# seed_boottime_before=%.6f\n# seed_boottime_after=%.6f\n", seed_before, seed_after);
    emit("# seed_realtime=%.6f\n# rand_status=%d\n", seed_real, status);
    if (rc_b < 0 || rc_a < 0)
        emit("# seed_vs_crng=inconnu(/dev/kmsg illisible)\n");
    else
        emit("# seed_vs_crng=%s\n",
             crng_b >= 0 ? "apres_init" : (crng_a < 0 ? "avant_init" : "pendant"));
    if (rc_b == 0 && rc_a == 0)
        emit("# seed_kmsg_unseeded_before=%d\n# seed_kmsg_unseeded_after=%d\n",
             unseeded_b, unseeded_a);
    fflush(g_out);

    BIGNUM *e = BN_new();
    BN_set_word(e, RSA_F4);
    char *e_dec = BN_bn2dec(e); /* valeur effectivement passée à RSA_generate_key_ex */
    emit("# e=%s\n", e_dec);
    OPENSSL_free(e_dec);
    int failures = 0, check_bits_fail = 0, check_e_fail = 0;

    for (int s = 0; s < nsizes; s++) {
        double t0 = now_clock(CLOCK_MONOTONIC);
        for (long i = 0; i < nkeys; i++) {
            RSA *rsa = RSA_new();
            if (rsa == NULL || RSA_generate_key_ex(rsa, sizes[s], e, NULL) != 1) {
                failures++;
                emit("# echec bits=%d index=%ld\n", sizes[s], i);
            } else {
                /* contrôles par clé : taille exacte du module et exposant public */
                int nbits = BN_num_bits(rsa->n);
                int e_ok = BN_is_word(rsa->e, RSA_F4);
                char *hex = BN_bn2hex(rsa->n);
                if (nbits != sizes[s] || !e_ok) {
                    if (nbits != sizes[s])
                        check_bits_fail++;
                    if (!e_ok)
                        check_e_fail++;
                    emit("# check_fail bits_demandes=%d bits_obtenus=%d e_ok=%d n=%s\n",
                         sizes[s], nbits, e_ok, hex);
                } else {
                    emit("K %d %s\n", sizes[s], hex);
                }
                OPENSSL_free(hex);
            }
            RSA_free(rsa);
            fflush(g_out); /* une clé écrite reste écrite même si la VM est coupée */
        }
        double dt = now_clock(CLOCK_MONOTONIC) - t0;
        emit("# gen_seconds_%d=%.3f\n", sizes[s], dt);
    }

    write_common_meta("end");
    emit("# check_bits_fail=%d\n# check_e_fail=%d\n", check_bits_fail, check_e_fail);
    emit("# failures=%d\n# complete=1\n", failures);
    fflush(g_out);
    fsync(ofd);
    fclose(g_out);
    if (g_mirror >= 0)
        close(g_mirror);
    BN_free(e);
    return (failures || check_bits_fail || check_e_fail) ? 1 : 0;
}
