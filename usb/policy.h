/* Which drives may be offered. Kept apart from Windows calls so it can be tested anywhere. */
#ifndef POLICY_H
#define POLICY_H
#include <stdint.h>

#define GB 1000000000ull
enum { BUS_USB = 7, BUS_SD = 12, BUS_MMC = 13 }; /* STORAGE_BUS_TYPE */

typedef struct {
    int number;          /* \\.\PhysicalDriveN */
    int bus, removable;  /* from the drive itself */
    int known;           /* every question about it was answered */
    int system;          /* Windows, its boot files or its page file live here */
    int source;          /* the Figment image or this program lives here */
    uint64_t size, used; /* used: bytes in files Windows can see */
    char model[96], serial[96], letters[64];
} Drive;

/* NULL when it may be offered, otherwise why not. Anything uncertain is refused. */
static const char *refuse(const Drive *d, uint64_t image) {
    if (!d->known) return "could not be identified";
    if (d->system) return "Windows is on it";
    if (d->bus != BUS_USB && d->bus != BUS_SD && d->bus != BUS_MMC) return "it is inside this computer";
    if (d->source) return "the Figment image is on it";
    if (d->size < image || d->size < 2 * GB) return "it is too small";
    return 0;
}

/* Big or fixed drives are often backup disks, so they need the word ERASE typed in full. */
static int needs_typing(const Drive *d) { return !d->removable || d->size > 128 * GB || d->used > 32 * GB; }

#endif
