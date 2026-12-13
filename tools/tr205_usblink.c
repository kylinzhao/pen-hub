// tr205_usblink.c — small IOKit helper for the Sogou TR205 pen on macOS.
//
//   drain  : open the pen's ADB interface and read whatever is stale on its bulk-IN
//            endpoint, so the adb server can start a clean handshake (no replug).
//   reset  : ask the kernel to re-enumerate the pen (equivalent to a USB replug).
//
// Build:  clang -O2 -framework IOKit -framework CoreFoundation -o tr205_usblink tr205_usblink.c
// Usage:  tr205_usblink drain [maxBytes]   |   tr205_usblink reset
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOKitLib.h>
#include <IOKit/IOCFPlugIn.h>
#include <IOKit/usb/IOUSBLib.h>
#include <IOKit/usb/USBSpec.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define TR205_VID 0x2207
#define TR205_ADB_IF 1

static int get_int(io_service_t s, const char *key, long long *out) {
    CFStringRef k = CFStringCreateWithCString(kCFAllocatorDefault, key, kCFStringEncodingUTF8);
    CFTypeRef ref = IORegistryEntryCreateCFProperty(s, k, kCFAllocatorDefault, 0);
    CFRelease(k);
    if (!ref) return -1;
    int ok = CFNumberGetValue((CFNumberRef)ref, kCFNumberLongLongType, out) ? 0 : -1;
    CFRelease(ref);
    return ok;
}

static io_service_t find_service(const char *cls, int vid, int want_iface, int *iface_out) {
    CFStringRef cls_str = CFStringCreateWithCString(kCFAllocatorDefault, cls, kCFStringEncodingUTF8);
    CFMutableDictionaryRef match = IOServiceMatching(cls);
    CFRelease(cls_str);
    if (!match) return 0;
    io_iterator_t it;
    if (IOServiceGetMatchingServices(kIOMainPortDefault, match, &it) != kIOReturnSuccess) return 0;
    io_service_t s, found = 0;
    while ((s = IOIteratorNext(it))) {
        long long v = 0, ifn = -1;
        if (get_int(s, "idVendor", &v) == 0 && v == vid) {
            if (want_iface < 0 || (get_int(s, "bInterfaceNumber", &ifn) == 0 && ifn == want_iface)) {
                found = s;
                if (iface_out && want_iface >= 0) *iface_out = (int)ifn;
                break;
            }
        }
        IOObjectRelease(s);
    }
    IOObjectRelease(it);
    return found;
}

static int drain(long max_bytes) {
    io_service_t svc = find_service("IOUSBHostInterface", TR205_VID, TR205_ADB_IF, NULL);
    if (!svc) { fprintf(stderr, "pen ADB interface not found on USB\n"); return 2; }

    IOCFPlugInInterface **plugin = NULL;
    SInt32 score = 0;
    IOReturn kr = IOCreatePlugInInterfaceForService(svc, kIOUSBInterfaceUserClientTypeID,
                                                     kIOCFPlugInInterfaceID, &plugin, &score);
    if (kr != kIOReturnSuccess) { fprintf(stderr, "plugin create failed: 0x%x\n", kr); return 3; }
    IOUSBInterfaceInterface300 **intf = NULL;
    (*plugin)->QueryInterface(plugin, CFUUIDGetUUIDBytes(kIOUSBInterfaceInterfaceID300), (void **)&intf);
    (*plugin)->Release(plugin);
    if (!intf) { fprintf(stderr, "QueryInterface failed\n"); return 3; }

    kr = (*intf)->USBInterfaceOpen(intf);
    if (kr != kIOReturnSuccess) { fprintf(stderr, "interface open failed: 0x%x (is adb running?)\n", kr); return 4; }

    UInt8 n = 0;
    (*intf)->GetNumEndpoints(intf, &n);
    UInt8 pipe_in = 0;
    for (UInt8 p = 1; p <= n; p++) {
        UInt8 dir = 0, num = 0, type = 0, iv = 0;
        UInt16 mps = 0;
        if ((*intf)->GetPipeProperties(intf, p, &dir, &num, &type, &mps, &iv) == kIOReturnSuccess) {
            printf("pipe %u: ep=%02X dir=%s type=%u maxPacket=%u\n", p,
                   (dir == kUSBIn ? 0x80 : 0) | num, dir == kUSBIn ? "IN" : "OUT", type, mps);
            if (dir == kUSBIn && type == kUSBBulk) pipe_in = p;
        }
    }
    if (!pipe_in) { fprintf(stderr, "no bulk IN pipe\n"); return 5; }

    static unsigned char buf[65536];
    long total = 0;
    int reads = 0;
    while (total < max_bytes) {
        UInt32 size = sizeof(buf);
        kr = (*intf)->ReadPipeTO(intf, pipe_in, buf, &size, 500, 1000);
        if (kr != kIOReturnSuccess) {
            printf("read %d: 0x%x (%s)\n", reads, kr, kr == kIOReturnTimeout ? "no more data" : "error");
            break;
        }
        reads++;
        total += size;
        printf("read %d: %u bytes, head:", reads, size);
        for (UInt32 k = 0; k < size && k < 16; k++) printf(" %02X", buf[k]);
        printf("\n");
        if (reads > 2000) break;
    }
    (*intf)->USBInterfaceClose(intf);
    (*intf)->Release(intf);
    IOObjectRelease(svc);
    printf("drained %ld bytes in %d reads\n", total, reads);
    return 0;
}

int main(int argc, char **argv) {
    if (argc >= 2 && strcmp(argv[1], "drain") == 0) {
        long maxb = argc >= 3 ? atol(argv[2]) : 4L * 1024 * 1024;
        return drain(maxb);
    }
    fprintf(stderr, "usage: %s drain [maxBytes]\n", argv[0]);
    return 1;
}
