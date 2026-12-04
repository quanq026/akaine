.section .routes_gates,"ax",%progbits
.p2align 4
.macro ROUTE_GATE name, label
.global \name
.type \name,%function
\name:
    mov x0, x8
    stp xzr, xzr, [x0]
    str xzr, [x0, #0x10]
    adr x1, \label
    b native_string_assign
.endm

ROUTE_GATE route_login_gate, route_login_uri
ROUTE_GATE route_aggregate_gate, route_aggregate_uri
ROUTE_GATE route_bundle_gate, route_bundle_uri

.include "route_strings.inc"
.section .note.GNU-stack,"",%progbits
