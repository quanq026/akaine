#include <link.h>
#include "akfc_core73_pins.h"

// Only the four verified file-I/O imports of the exact Akaine QA core are used.
static uintptr_t akaine_core_base() {
    uintptr_t found = 0;
    dl_iterate_phdr([](dl_phdr_info* info, size_t, void* output) -> int {
        if (!info->dlpi_name || !info->dlpi_addr) return 0;
        const char* tail = strrchr(info->dlpi_name, '/');
        if (strcmp(tail ? tail+1 : info->dlpi_name, "libcocos2dcpp.so")) return 0;
        bool rx = false, rw = false, relro = false;
        for (size_t i = 0; i < info->dlpi_phnum; ++i) {
            const auto& p = info->dlpi_phdr[i];
            rx |= p.p_type == PT_LOAD && p.p_flags == (PF_R|PF_X) && p.p_vaddr == 0
                && p.p_filesz == akfc_rx_end && p.p_memsz == akfc_rx_end;
            rw |= p.p_type == PT_LOAD && p.p_flags == (PF_R|PF_W) && p.p_vaddr == akfc_rw_start
                && p.p_filesz == akfc_rw_file_size && p.p_memsz == akfc_rw_memory_size;
            relro |= p.p_type == PT_GNU_RELRO && p.p_vaddr == akfc_relro_start
                && p.p_memsz == akfc_relro_end-akfc_relro_start;
        }
        if (rx && rw && relro
            && !memcmp(reinterpret_cast<const void*>(info->dlpi_addr+akfc_note_va),akfc_note,sizeof(akfc_note)))
            *static_cast<uintptr_t*>(output) = info->dlpi_addr;
        return 1;
    }, &found);
    return found;
}

static bool hook_fopen_in_module(const char* name) {
    if (strcmp(name, "libcocos2dcpp.so")) return false;
    static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
    static bool installed = false;
    if (pthread_mutex_lock(&lock)) return false;
    if (installed) {
        pthread_mutex_unlock(&lock);
        return true;
    }
    const bool success = [] {
        const uintptr_t base = akaine_core_base();
        const long size = sysconf(_SC_PAGESIZE);
        if (!base || (size != 4096 && size != 16384)) return false;
        const auto page_size = static_cast<uintptr_t>(size);
        const uintptr_t page = (base+akfc_slots[0]) & ~(page_size-1);
        if (page < base+akfc_relro_start || page+page_size > base+akfc_relro_end) return false;
        const char* symbols[] = {"fopen","open","__open_2","stat"};
        void* replacements[] = {reinterpret_cast<void*>(hooked_fopen),reinterpret_cast<void*>(hooked_open),
            reinterpret_cast<void*>(hooked_open_2),reinterpret_cast<void*>(hooked_stat)};
        void** slots[4];
        void* originals[4];
        for (size_t i = 0; i < 4; ++i) {
            const uintptr_t slot = base+akfc_slots[i];
            if (slot < page || slot+sizeof(void*) > page+page_size) return false;
            slots[i] = reinterpret_cast<void**>(slot);
            originals[i] = *slots[i];
            if (!originals[i] || originals[i] != dlsym(RTLD_DEFAULT,symbols[i])) return false;
        }
        if (mprotect(reinterpret_cast<void*>(page),page_size,PROT_READ|PROT_WRITE)) return false;
        real_fopen = reinterpret_cast<decltype(real_fopen)>(originals[0]);
        real_open = reinterpret_cast<decltype(real_open)>(originals[1]);
        real_open_2 = reinterpret_cast<decltype(real_open_2)>(originals[2]);
        real_stat = reinterpret_cast<decltype(real_stat)>(originals[3]);
        for (size_t i = 0; i < 4; ++i) __atomic_store_n(slots[i],replacements[i],__ATOMIC_RELEASE);
        if (mprotect(reinterpret_cast<void*>(page),page_size,PROT_READ) == 0) return true;
        for (size_t i = 0; i < 4; ++i) __atomic_store_n(slots[i],originals[i],__ATOMIC_RELEASE);
        if (mprotect(reinterpret_cast<void*>(page),page_size,PROT_READ))
            LOGE("Could not restore the AKFC import page protection");
        return false;
    }();
    installed = success;
    pthread_mutex_unlock(&lock);
    return success;
}
