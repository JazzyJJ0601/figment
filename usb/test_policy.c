#include "policy.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    Drive stick = {.number = 2, .bus = BUS_USB, .removable = 1, .known = 1, .size = 16 * GB}, d;
    assert(!refuse(&stick, GB) && !needs_typing(&stick));
    d = stick; d.system = 1; assert(refuse(&d, GB));            /* Windows To Go */
    d = stick; d.known = 0; assert(refuse(&d, GB));
    d = stick; d.source = 1; assert(refuse(&d, GB));
    d = stick; d.size = GB; assert(refuse(&d, GB));
    d = stick; d.size = 4 * GB; assert(refuse(&d, 5 * GB));
    for (int bus = 0; bus < 32; bus++) {                          /* NVMe, SATA, RAID, virtual, unknown... */
        d = stick; d.bus = bus;
        assert(!refuse(&d, GB) == (bus == BUS_USB || bus == BUS_SD || bus == BUS_MMC));
    }
    d = stick; d.removable = 0; assert(needs_typing(&d));
    d = stick; d.size = 2000 * GB; assert(needs_typing(&d));
    d = stick; d.used = 60 * GB; assert(needs_typing(&d));
    puts("policy ok");
}
