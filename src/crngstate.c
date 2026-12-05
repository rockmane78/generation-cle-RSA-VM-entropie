/*
 * crngstate.c - affiche l'état du CRNG du noyau, sans attendre ni le perturber.
 *
 * getrandom(1 octet, GRND_NONBLOCK) :
 *   - CRNG prêt     -> renvoie 1 octet           -> affiche « pret »
 *   - CRNG pas prêt -> renvoie -1, errno=EAGAIN  -> affiche « pas_pret(EAGAIN) »
 * Dans le noyau 6.12, ce chemin ne déclenche pas try_to_generate_entropy() (contrairement à
 * une lecture de /dev/urandom) : la mesure ne change pas le moment de l'initialisation.
 */
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/random.h>

int main(void)
{
    unsigned char b;
    ssize_t r = getrandom(&b, 1, GRND_NONBLOCK);
    if (r == 1)
        puts("pret");
    else if (r < 0 && errno == EAGAIN)
        puts("pas_pret(EAGAIN)");
    else
        printf("erreur(%s)\n", r < 0 ? strerror(errno) : "lecture courte");
    return 0;
}
