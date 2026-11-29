#include <stdint.h>
/* A stand-in for NetWasm's named terminal host hook. The production
   signature is obtained from the actual AOT binary, never this fixture. */
__attribute__((import_module("netwasm.host.v1"),import_name("report_terminal_exception_v2")))
extern void terminal_report(uintptr_t message, uint32_t type_id);
__attribute__((export_name("test_terminal_trap")))
void test_terminal_trap(void) { terminal_report(0,42); }
