/* Figment-USB.exe: turns a USB drive into a Figment starter. Plain Win32, nothing to install. */
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <winioctl.h>
#include <winhttp.h>
#include <bcrypt.h>
#include <commctrl.h>
#include <shlobj.h>
#include <stdio.h>
#include <wchar.h>
#include "policy.h"

#define SITE L"https://github.com/JazzyJJ0601/figment/releases/latest/download/"
#define CHUNK (4u << 20)
#define MAX_DRIVES 64
enum { ID_LIST = 100, ID_REFRESH, ID_AGREE, ID_GO, ID_TYPED, ID_RESTART, TIMER_DEVICES = 1,
       WM_STATUS = WM_APP + 1, WM_PROGRESS, WM_FINISHED };

static HWND win, list, agree, go, bar, status, refresh, typed, typed_label, intro, heading, step1, restart_button;
static HFONT font, big, bold;
static Drive shown[MAX_DRIVES];
static int shown_count, busy, finished;
static wchar_t image[MAX_PATH];
static uint64_t image_size;

/* Small helpers ------------------------------------------------------------------------------------------------ */

static void say(const wchar_t *format, ...) {
    wchar_t *text = malloc(1024 * sizeof *text);
    va_list args;
    va_start(args, format);
    _vsnwprintf(text, 1023, format, args);
    text[1023] = 0;
    va_end(args);
    PostMessageW(win, WM_STATUS, 0, (LPARAM)text);
}

static void progress(uint64_t done, uint64_t total) {
    static int last = -1;
    int now = total ? (int)(done * 1000 / total) : 0;
    if (now != last) PostMessageW(win, WM_PROGRESS, last = now, 0);
}

static HANDLE open_disk(int number, DWORD access) {
    wchar_t path[64];
#ifdef TEST_FILE
    /* tools/test-usb-maker: one pretend stick that is really a file. */
    if (number != 2) return INVALID_HANDLE_VALUE;
    return CreateFileW(TEST_FILE, access, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING, 0, 0);
#endif
    swprintf(path, 64, L"\\\\.\\PhysicalDrive%d", number);
    return CreateFileW(path, access, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING,
                       access & GENERIC_WRITE ? FILE_FLAG_NO_BUFFERING | FILE_FLAG_WRITE_THROUGH : 0, 0);
}

/* The physical drives behind a volume such as \\.\C: . Returns 0 if Windows will not say. */
static int volume_disks(const wchar_t *volume, DWORD *numbers, int max) {
    char buffer[1024];
    DWORD got;
    HANDLE h = CreateFileW(volume, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING, 0, 0);
    if (h == INVALID_HANDLE_VALUE) return 0;
    BOOL ok = DeviceIoControl(h, IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS, 0, 0, buffer, sizeof buffer, &got, 0);
    CloseHandle(h);
    if (!ok) return 0;
    VOLUME_DISK_EXTENTS *e = (void *)buffer;
    int n = 0;
    for (DWORD i = 0; i < e->NumberOfDiskExtents && n < max; i++) numbers[n++] = e->Extents[i].DiskNumber;
    return n;
}

static int path_on_disk(const wchar_t *path, int number) {
    wchar_t root[MAX_PATH], volume[80];
    DWORD disks[16];
    if (!path[0] || !GetVolumePathNameW(path, root, MAX_PATH) ||
        !GetVolumeNameForVolumeMountPointW(root, volume, 80)) return 0;
    volume[wcslen(volume) - 1] = 0;
    for (int n = volume_disks(volume, disks, 16); n-- > 0;) if ((int)disks[n] == number) return 1;
    return 0;
}

/* Drives -------------------------------------------------------------------------------------------------------- */

static void copy_text(char *to, size_t room, const char *base, DWORD offset) {
    to[0] = 0;
    if (!offset) return;
    const char *from = base + offset;
    while (*from == ' ') from++;
    snprintf(to, room, "%s", from);
    for (size_t n = strlen(to); n && to[n - 1] == ' ';) to[--n] = 0;
}

/* Everything about one drive, asked afresh each time. */
static int describe(HANDLE h, int number, Drive *d) {
    char buffer[2048] = {0};
    STORAGE_PROPERTY_QUERY query = {.PropertyId = StorageDeviceProperty, .QueryType = PropertyStandardQuery};
    STORAGE_DEVICE_DESCRIPTOR *s = (void *)buffer;
    GET_LENGTH_INFORMATION length;
    DWORD got;
    memset(d, 0, sizeof *d);
    d->number = number;
#ifdef TEST_FILE
    LARGE_INTEGER test_size;
    GetFileSizeEx(h, &test_size);
    *d = (Drive){.number = number, .bus = BUS_USB, .removable = 1, .known = 1, .size = test_size.QuadPart, .used = 900000000,
                 .model = "Pretend USB Stick", .serial = "TEST", .letters = "E:"};
    return 1;
#endif
    if (!DeviceIoControl(h, IOCTL_STORAGE_QUERY_PROPERTY, &query, sizeof query, buffer, sizeof buffer - 1, &got, 0)) return 0;
    d->bus = s->BusType;
    d->removable = s->RemovableMedia;
    copy_text(d->model, sizeof d->model, buffer, s->ProductIdOffset);
    copy_text(d->serial, sizeof d->serial, buffer, s->SerialNumberOffset);
    if (!DeviceIoControl(h, IOCTL_DISK_GET_LENGTH_INFO, 0, 0, &length, sizeof length, &got, 0)) return 0;
    d->size = length.Length.QuadPart;

    /* Any volume with system files counts, whether or not it has a letter. */
    wchar_t name[MAX_PATH], folder[MAX_PATH];
    GetWindowsDirectoryW(folder, MAX_PATH);
    d->system = path_on_disk(folder, number);
    GetModuleFileNameW(0, folder, MAX_PATH);
    d->source = path_on_disk(folder, number) || path_on_disk(image, number);
    int windows_found = 0;
    HANDLE find = FindFirstVolumeW(name, MAX_PATH);
    if (find == INVALID_HANDLE_VALUE) return 0;
    do {
        DWORD disks[16];
        wchar_t bare[MAX_PATH], letters[256], test[MAX_PATH];
        wcscpy(bare, name);
        bare[wcslen(bare) - 1] = 0;
        int on = 0;
        for (int n = volume_disks(bare, disks, 16); n-- > 0;) { windows_found = 1; if ((int)disks[n] == number) on = 1; }
        if (!on) continue;
        static const wchar_t *marks[] = {L"pagefile.sys", L"hiberfil.sys", L"swapfile.sys", L"Windows\\System32\\ntoskrnl.exe",
                                         L"EFI\\Microsoft\\Boot\\bootmgfw.efi", L"Boot\\BCD"};
        /* A Windows installer stick has boot files too, so those only count on drives that are not removable. */
        for (int i = 0; i < 6; i++) {
            swprintf(test, MAX_PATH, L"%ls%ls", name, marks[i]);
            if (GetFileAttributesW(test) != INVALID_FILE_ATTRIBUTES && (i < 4 || !d->removable)) d->system = 1;
        }
        ULARGE_INTEGER total, spare;
        if (GetDiskFreeSpaceExW(name, 0, &total, &spare)) d->used += total.QuadPart - spare.QuadPart;
        if (GetVolumePathNamesForVolumeNameW(name, letters, 256, &got))
            for (wchar_t *p = letters; *p; p += wcslen(p) + 1)
                if (wcslen(p) <= 3 && strlen(d->letters) < 56)
                    sprintf(d->letters + strlen(d->letters), "%s%c:", d->letters[0] ? " " : "", (char)p[0]);
    } while (FindNextVolumeW(find, name, MAX_PATH));
    FindVolumeClose(find);
    /* If not one volume could be traced to its drive, then neither could Windows itself: trust nothing. */
    d->known = windows_found;
    return 1;
}

static int same(const Drive *a, const Drive *b) {
    return a->number == b->number && a->size == b->size && a->bus == b->bus && !strcmp(a->model, b->model) &&
           !strcmp(a->serial, b->serial);
}

static void fill_list(void) {
    int old = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
    Drive before = {0};
    if (old >= 0 && old < shown_count) before = shown[old];
    SendMessageW(list, LB_RESETCONTENT, 0, 0);
    shown_count = 0;
    int again = -1;
    for (int n = 0; n < MAX_DRIVES; n++) {
        Drive d;
        HANDLE h = open_disk(n, 0);
        if (h == INVALID_HANDLE_VALUE) continue;
        int ok = describe(h, n, &d);
        CloseHandle(h);
        if (!ok || refuse(&d, image_size)) continue;
        wchar_t line[300];
        swprintf(line, 300, L"%hs   %.0f GB   %hs%ls", d.model[0] ? d.model : "USB drive", d.size / 1e9, d.letters,
                 d.used > 50000000 ? L"   has files on it" : L"");
        if (old >= 0 && same(&d, &before)) again = shown_count;
        shown[shown_count++] = d;
        SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)line);
    }
    if (again >= 0) SendMessageW(list, LB_SETCURSEL, again, 0);
    else SendMessageW(agree, BM_SETCHECK, BST_UNCHECKED, 0);
    if (!shown_count) SendMessageW(list, LB_ADDSTRING, 0, (LPARAM)L"No USB drive found. Plug one in: 2 GB or more.");
}

/* The image ----------------------------------------------------------------------------------------------------- */

typedef struct { BCRYPT_ALG_HANDLE alg; BCRYPT_HASH_HANDLE hash; } Sha;
static int sha_start(Sha *s) {
    return !BCryptOpenAlgorithmProvider(&s->alg, BCRYPT_SHA256_ALGORITHM, 0, 0) && !BCryptCreateHash(s->alg, &s->hash, 0, 0, 0, 0, 0);
}
static void sha_end(Sha *s, char *hex) {
    unsigned char sum[32];
    BCryptFinishHash(s->hash, sum, 32, 0);
    BCryptDestroyHash(s->hash);
    BCryptCloseAlgorithmProvider(s->alg, 0);
    for (int i = 0; i < 32; i++) sprintf(hex + 2 * i, "%02x", sum[i]);
}

/* A Figment disc says so in its ISO 9660 header. */
static int is_figment(const wchar_t *path, uint64_t *size) {
    char header[80] = {0};
    DWORD got = 0;
    LARGE_INTEGER at = {.QuadPart = 32768}, total;
    HANDLE h = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, 0, 0);
    if (h == INVALID_HANDLE_VALUE) return 0;
    int ok = GetFileSizeEx(h, &total) && SetFilePointerEx(h, at, 0, FILE_BEGIN) && ReadFile(h, header, 72, &got, 0) &&
             got == 72 && !memcmp(header + 1, "CD001", 5) && !memcmp(header + 40, "FIGMENT", 7);
    CloseHandle(h);
    if (ok) *size = total.QuadPart;
    return ok;
}

static void find_image(void) {
    wchar_t folder[MAX_PATH], pattern[MAX_PATH];
    WIN32_FIND_DATAW f;
    GetModuleFileNameW(0, folder, MAX_PATH);
    *wcsrchr(folder, '\\') = 0;
    swprintf(pattern, MAX_PATH, L"%ls\\figment*.iso", folder);
    HANDLE h = FindFirstFileW(pattern, &f);
    if (h == INVALID_HANDLE_VALUE) return;
    do {
        swprintf(image, MAX_PATH, L"%ls\\%ls", folder, f.cFileName);
        if (is_figment(image, &image_size)) { FindClose(h); return; }
    } while (FindNextFileW(h, &f));
    FindClose(h);
    image[0] = 0;
}

/* Fetch over HTTPS into a file, or into text when out is INVALID_HANDLE_VALUE. */
static int fetch(const wchar_t *name, HANDLE out, char *text, size_t room, char *hex) {
    wchar_t url[300], host[128], path[512];
    swprintf(url, 300, L"%ls%ls", SITE, name);
    URL_COMPONENTS u = {.dwStructSize = sizeof u, .lpszHostName = host, .dwHostNameLength = 128, .lpszUrlPath = path, .dwUrlPathLength = 512};
    WinHttpCrackUrl(url, 0, 0, &u);
    int ok = 0;
    Sha sha;
    HINTERNET s = WinHttpOpen(L"Figment-USB", WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, 0, 0, 0), c = 0, r = 0;
    if (s && (c = WinHttpConnect(s, host, INTERNET_DEFAULT_HTTPS_PORT, 0)) &&
        (r = WinHttpOpenRequest(c, L"GET", path, 0, 0, 0, WINHTTP_FLAG_SECURE)) &&
        WinHttpSendRequest(r, 0, 0, 0, 0, 0, 0) && WinHttpReceiveResponse(r, 0)) {
        DWORD code = 0, n = sizeof code, got;
        wchar_t length[32] = L"0";
        WinHttpQueryHeaders(r, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, 0, &code, &n, 0);
        n = sizeof length;
        WinHttpQueryHeaders(r, WINHTTP_QUERY_CONTENT_LENGTH, 0, length, &n, 0);
        uint64_t total = _wcstoui64(length, 0, 10), done = 0;
        char *b = malloc(1 << 20);
        size_t used = 0;
        ok = code == 200 && sha_start(&sha);
        while (ok && WinHttpReadData(r, b, 1 << 20, &got)) {
            if (!got) break;
            if (out == INVALID_HANDLE_VALUE) {
                if (used + got >= room) { ok = 0; break; }
                memcpy(text + used, b, got);
                text[used += got] = 0;
            } else {
                DWORD wrote;
                ok = WriteFile(out, b, got, &wrote, 0) && wrote == got;
                BCryptHashData(sha.hash, (PUCHAR)b, got, 0);
                progress(done += got, total);
            }
        }
        if (total && out != INVALID_HANDLE_VALUE && done != total) ok = 0;
        if (code == 200 && hex) sha_end(&sha, hex);
        free(b);
    }
    if (r) WinHttpCloseHandle(r);
    if (c) WinHttpCloseHandle(c);
    if (s) WinHttpCloseHandle(s);
    return ok;
}

static const wchar_t *download(void) {
    wchar_t folder[MAX_PATH], part[MAX_PATH];
    char wanted[256] = {0}, hex[65] = {0};
    PWSTR downloads;
    say(L"Downloading Figment (about 1 GB)...");
    if (!fetch(L"figment.iso.sha256", INVALID_HANDLE_VALUE, wanted, sizeof wanted, hex) || strlen(wanted) < 64)
        return L"Figment could not be downloaded. Check your internet connection and try again.";
    if (SHGetKnownFolderPath(&FOLDERID_Downloads, 0, 0, &downloads)) return L"Your Downloads folder was not found.";
    wcsncpy(folder, downloads, MAX_PATH - 24);
    folder[MAX_PATH - 24] = 0;
    CoTaskMemFree(downloads);
    swprintf(part, MAX_PATH, L"%ls\\figment.iso.part", folder);
    HANDLE h = CreateFileW(part, GENERIC_WRITE, 0, 0, CREATE_ALWAYS, 0, 0);
    if (h == INVALID_HANDLE_VALUE) return L"There is no room or permission to save the download.";
    int ok = fetch(L"figment.iso", h, 0, 0, hex);
    CloseHandle(h);
    if (!ok || _strnicmp(wanted, hex, 64)) {
        DeleteFileW(part);
        return ok ? L"The download was damaged, so it was thrown away. Please try again." : L"The download stopped early. Please try again.";
    }
    wchar_t ready[MAX_PATH];
    swprintf(ready, MAX_PATH, L"%ls\\figment.iso", folder);
    if (!MoveFileExW(part, ready, MOVEFILE_REPLACE_EXISTING) || !is_figment(ready, &image_size)) return L"The download could not be used.";
    wcscpy(image, ready);
    return 0;
}

/* Writing -------------------------------------------------------------------------------------------------------- */

/* Copy or compare. The first block goes last, so a half-written drive never looks finished. */
static const wchar_t *pass(HANDLE source, HANDLE target, int check) {
    char *a = VirtualAlloc(0, CHUNK, MEM_COMMIT, PAGE_READWRITE), *b = VirtualAlloc(0, CHUNK, MEM_COMMIT, PAGE_READWRITE);
    const wchar_t *wrong = a && b ? 0 : L"Not enough memory.";
    uint64_t blocks = (image_size + CHUNK - 1) / CHUNK;
    for (uint64_t i = 0; i < blocks && !wrong; i++) {
        LARGE_INTEGER at = {.QuadPart = (check ? i : (i + 1) % blocks) * (uint64_t)CHUNK};
        DWORD got = 0, done = 0;
        memset(a, 0, CHUNK);
        if (!SetFilePointerEx(source, at, 0, FILE_BEGIN) || !ReadFile(source, a, CHUNK, &got, 0) || !got) {
            wrong = L"The Figment image could not be read.";
            break;
        }
        DWORD whole = (got + 4095) & ~4095u;
        SetFilePointerEx(target, at, 0, FILE_BEGIN);
        if (!check) {
            if (!WriteFile(target, a, whole, &done, 0) || done != whole) wrong = L"Writing failed. Try another USB port or drive.";
        } else if (!ReadFile(target, b, whole, &done, 0) || done != whole || memcmp(a, b, got))
            wrong = L"The drive did not keep what was written. It may be worn out, so please use another one.";
        progress(i + 1, blocks);
    }
    if (a) VirtualFree(a, 0, MEM_RELEASE);
    if (b) VirtualFree(b, 0, MEM_RELEASE);
    return wrong;
}

static const wchar_t *write_drive(const Drive *chosen) {
    HANDLE volumes[32], find, disk = INVALID_HANDLE_VALUE, source = INVALID_HANDLE_VALUE;
    int count = 0;
    DWORD got;
    wchar_t name[MAX_PATH];
    const wchar_t *wrong = 0;
    Drive now;

    say(L"Checking the drive once more...");
    disk = open_disk(chosen->number, GENERIC_READ | GENERIC_WRITE);
    if (disk == INVALID_HANDLE_VALUE) return L"The drive could not be opened. Unplug it, plug it in and try again.";
    /* Asked through the very handle that will be written to, so a swapped drive cannot slip in. */
    if (!describe(disk, chosen->number, &now) || !same(&now, chosen) || refuse(&now, image_size)) {
        CloseHandle(disk);
        return L"The drive changed since you chose it. Nothing was written. Please choose again.";
    }
    source = CreateFileW(image, GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, FILE_FLAG_SEQUENTIAL_SCAN, 0);
    if (source == INVALID_HANDLE_VALUE) wrong = L"The Figment image could not be opened.";

    /* Lock every volume on it. If a program is still using one, stop before changing anything. */
    find = wrong ? INVALID_HANDLE_VALUE : FindFirstVolumeW(name, MAX_PATH);
    if (find != INVALID_HANDLE_VALUE) {
        do {
            DWORD disks[16];
            int on = 0;
            name[wcslen(name) - 1] = 0;
            for (int n = volume_disks(name, disks, 16); n-- > 0;) if ((int)disks[n] == chosen->number) on = 1;
            if (!on) continue;
            HANDLE v = CreateFileW(name, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, 0, OPEN_EXISTING, 0, 0);
            int locked = 0;
            for (int i = 0; v != INVALID_HANDLE_VALUE && i < 20 && !locked; i++)
                if (!(locked = DeviceIoControl(v, FSCTL_LOCK_VOLUME, 0, 0, 0, 0, &got, 0))) Sleep(250);
            if (!locked || count == 32) {
                if (v != INVALID_HANDLE_VALUE) CloseHandle(v);
                wrong = L"Something is still using the drive. Close its windows and files, then try again. Nothing was written.";
                break;
            }
            volumes[count++] = v;
        } while (FindNextVolumeW(find, name, MAX_PATH));
        FindVolumeClose(find);
    }
    if (!wrong) {
        for (int i = 0; i < count; i++) DeviceIoControl(volumes[i], FSCTL_DISMOUNT_VOLUME, 0, 0, 0, 0, &got, 0);
        say(L"Writing Figment to the drive. Do not unplug it.");
        wrong = pass(source, disk, 0);
        FlushFileBuffers(disk);
    }
    if (!wrong) {
        say(L"Checking every byte...");
        wrong = pass(source, disk, 1);
    }
    for (int i = 0; i < count; i++) CloseHandle(volumes[i]);
    DeviceIoControl(disk, IOCTL_DISK_UPDATE_PROPERTIES, 0, 0, 0, 0, &got, 0);
    CloseHandle(disk);
    if (source != INVALID_HANDLE_VALUE) CloseHandle(source);
    return wrong;
}

static DWORD WINAPI work(void *chosen) {
    const wchar_t *wrong = image[0] ? 0 : download();
    if (!wrong) wrong = write_drive(chosen);
    free(chosen);
    PostMessageW(win, WM_FINISHED, 0, (LPARAM)wrong);
    return 0;
}

/* Window ---------------------------------------------------------------------------------------------------------- */

static Drive *selected(void) {
    int i = (int)SendMessageW(list, LB_GETCURSEL, 0, 0);
    return i >= 0 && i < shown_count ? &shown[i] : 0;
}

static void update(void) {
    Drive *d = selected();
    int typing = d && needs_typing(d), ready = d && SendMessageW(agree, BM_GETCHECK, 0, 0) == BST_CHECKED;
    wchar_t word[16] = L"";
    GetWindowTextW(typed, word, 16);
    ShowWindow(typed, typing && !busy ? SW_SHOW : SW_HIDE);
    ShowWindow(typed_label, typing && !busy ? SW_SHOW : SW_HIDE);
    EnableWindow(go, !busy && !finished && ready && (!typing || !wcscmp(word, L"ERASE")));
    EnableWindow(list, !busy);
    EnableWindow(refresh, !busy);
    EnableWindow(agree, !busy && d);
}

static void start(void) {
    Drive *d = selected();
    wchar_t text[900];
    if (!d) return;
    swprintf(text, 900, L"EVERYTHING on this drive will be permanently erased:\n\n%hs   %.0f GB   %hs\n\n%ls"
             L"This cannot be undone. Your computer's own drives are not touched.\n\nErase this drive?",
             d->model[0] ? d->model : "USB drive", d->size / 1e9, d->letters,
             d->used > 50000000 ? L"It has files on it. Copy anything you want to keep to somewhere else first.\n\n" : L"");
    if (MessageBoxW(win, text, L"Last check", MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2) != IDYES) return;
    Drive *copy = malloc(sizeof *copy);
    *copy = *d;
    busy = 1;
    update();
    CloseHandle(CreateThread(0, 0, work, copy, 0, 0));
}

static void restart(void) {
    if (MessageBoxW(win, L"Save your work first. Windows will restart and show a blue menu.\n\nChoose \"Use a device\", then your USB "
                    L"drive.\n\nIf Figment does not start, turn off Secure Boot in the computer's firmware settings. If you use "
                    L"BitLocker, have your recovery key ready before you do: aka.ms/myrecoverykey\n\nRestart now?",
                    L"Restart into Figment", MB_YESNO | MB_ICONINFORMATION | MB_DEFBUTTON2) == IDYES) {
        wchar_t command[MAX_PATH + 32], folder[MAX_PATH];
        STARTUPINFOW s = {.cb = sizeof s};
        PROCESS_INFORMATION p;
        GetSystemDirectoryW(folder, MAX_PATH);
        swprintf(command, MAX_PATH + 32, L"\"%ls\\shutdown.exe\" /r /o /t 0", folder);
        if (CreateProcessW(0, command, 0, 0, 0, CREATE_NO_WINDOW, 0, 0, &s, &p)) { CloseHandle(p.hThread); CloseHandle(p.hProcess); }
    }
}

static HWND add(const wchar_t *kind, const wchar_t *text, DWORD style, int x, int y, int w, int h, int id, HFONT f, int dpi) {
    HWND c = CreateWindowExW(!wcscmp(kind, L"LISTBOX") || !wcscmp(kind, L"EDIT") ? WS_EX_CLIENTEDGE : 0, kind, text,
                             WS_CHILD | WS_VISIBLE | style, MulDiv(x, dpi, 96), MulDiv(y, dpi, 96), MulDiv(w, dpi, 96),
                             MulDiv(h, dpi, 96), win, (HMENU)(INT_PTR)id, 0, 0);
    SendMessageW(c, WM_SETFONT, (WPARAM)f, 1);
    return c;
}

static LRESULT CALLBACK handle(HWND h, UINT m, WPARAM w, LPARAM l) {
    switch (m) {
    case WM_COMMAND:
        if (LOWORD(w) == ID_REFRESH) fill_list();
        if (LOWORD(w) == ID_LIST && HIWORD(w) == LBN_SELCHANGE) {
            /* A new choice needs a new yes. */
            SendMessageW(agree, BM_SETCHECK, BST_UNCHECKED, 0);
            SetWindowTextW(typed, L"");
        }
        if (LOWORD(w) == ID_GO) start();
        if (LOWORD(w) == ID_RESTART) restart();
        update();
        return 0;
    case WM_DEVICECHANGE: SetTimer(h, TIMER_DEVICES, 1200, 0); return TRUE;
    case WM_TIMER: KillTimer(h, TIMER_DEVICES); if (!busy && !finished) { fill_list(); update(); } return 0;
    case WM_STATUS: SetWindowTextW(status, (wchar_t *)l); free((void *)l); return 0;
    case WM_PROGRESS: SendMessageW(bar, PBM_SETPOS, w, 0); return 0;
    case WM_FINISHED:
        busy = 0;
        finished = !l;
        SetWindowTextW(status, l ? (wchar_t *)l : L"Done. Your Figment USB is ready.");
        SendMessageW(bar, PBM_SETPOS, l ? 0 : 1000, 0);
        if (l) fill_list();
        else ShowWindow(restart_button, SW_SHOW);
        update();
        return 0;
    case WM_CTLCOLORSTATIC: SetBkMode((HDC)w, TRANSPARENT); return (LRESULT)GetSysColorBrush(COLOR_WINDOW);
    case WM_CLOSE:
        if (busy && MessageBoxW(h, L"The drive is still being written and will not work if you stop now.\n\nStop anyway?", L"Figment",
                                MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2) != IDYES) return 0;
        DestroyWindow(h);
        return 0;
    case WM_DESTROY: PostQuitMessage(0); return 0;
    }
    return DefWindowProcW(h, m, w, l);
}

int WINAPI wWinMain(HINSTANCE self, HINSTANCE unused, PWSTR args, int show) {
    (void)unused; (void)args;
    INITCOMMONCONTROLSEX cc = {sizeof cc, ICC_PROGRESS_CLASS | ICC_STANDARD_CLASSES};
    InitCommonControlsEx(&cc);
    WNDCLASSW c = {.lpfnWndProc = handle, .hInstance = self, .lpszClassName = L"Figment", .hIcon = LoadIconW(self, MAKEINTRESOURCEW(1)),
                   .hCursor = LoadCursorW(0, IDC_ARROW), .hbrBackground = GetSysColorBrush(COLOR_WINDOW)};
    RegisterClassW(&c);
    HDC screen = GetDC(0);
    int dpi = GetDeviceCaps(screen, LOGPIXELSY);
    ReleaseDC(0, screen);
    RECT r = {0, 0, MulDiv(560, dpi, 96), MulDiv(500, dpi, 96)};
    DWORD style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX;
    AdjustWindowRect(&r, style, 0);
    win = CreateWindowW(L"Figment", L"Figment USB maker", style, CW_USEDEFAULT, CW_USEDEFAULT, r.right - r.left, r.bottom - r.top, 0, 0, self, 0);
#define FONT(size, weight) CreateFontW(-MulDiv(size, dpi, 96), 0, 0, 0, weight, 0, 0, 0, 0, 0, 0, CLEARTYPE_QUALITY, 0, L"Segoe UI")
    font = FONT(14, FW_NORMAL); bold = FONT(14, FW_SEMIBOLD); big = FONT(24, FW_SEMIBOLD);
    find_image();
    heading = add(L"STATIC", L"Make a Figment USB", 0, 28, 22, 500, 34, 0, big, dpi);
    intro = add(L"STATIC", image[0] ? L"Figment is ready beside this program. Pick the USB drive to start your computer from."
                                    : L"Figment will be downloaded first (about 1 GB). Pick the USB drive to start your computer from.",
                0, 28, 60, 504, 40, 0, font, dpi);
    step1 = add(L"STATIC", L"USB drives and memory cards", 0, 28, 110, 300, 20, 0, bold, dpi);
    refresh = add(L"BUTTON", L"Look again", WS_TABSTOP, 432, 104, 100, 28, ID_REFRESH, font, dpi);
    list = add(L"LISTBOX", L"", WS_TABSTOP | WS_VSCROLL | LBS_NOTIFY | LBS_NOINTEGRALHEIGHT, 28, 138, 504, 104, ID_LIST, font, dpi);
    add(L"STATIC", L"Drives inside your computer are never listed here.", 0, 28, 248, 504, 20, 0, font, dpi);
    agree = add(L"BUTTON", L"I understand EVERYTHING on this drive will be wiped", WS_TABSTOP | BS_AUTOCHECKBOX, 28, 282, 504, 24, ID_AGREE, bold, dpi);
    typed_label = add(L"STATIC", L"This is a large drive and may hold backups. To go on, type ERASE:", 0, 28, 316, 400, 20, 0, font, dpi);
    typed = add(L"EDIT", L"", WS_TABSTOP | ES_UPPERCASE, 432, 312, 100, 26, ID_TYPED, font, dpi);
    go = add(L"BUTTON", L"Erase it and make my Figment USB", WS_TABSTOP, 28, 350, 504, 40, ID_GO, bold, dpi);
    bar = add(PROGRESS_CLASSW, L"", 0, 28, 406, 504, 10, 0, font, dpi);
    SendMessageW(bar, PBM_SETRANGE32, 0, 1000);
    status = add(L"STATIC", L"Nothing has been changed yet.", 0, 28, 426, 504, 40, 0, font, dpi);
    restart_button = add(L"BUTTON", L"Restart into Figment...", WS_TABSTOP, 332, 456, 200, 32, ID_RESTART, bold, dpi);
    ShowWindow(restart_button, SW_HIDE);
    fill_list();
    update();
    ShowWindow(win, show);
    MSG msg;
    while (GetMessageW(&msg, 0, 0, 0) > 0)
        if (!IsDialogMessageW(win, &msg)) { TranslateMessage(&msg); DispatchMessageW(&msg); }
    return 0;
}
