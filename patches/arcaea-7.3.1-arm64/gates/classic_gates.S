.section .classic_gates,"ax",%progbits
.p2align 4
.global aether_condition_gate
aether_condition_gate:
    adrp x30, native_aether_continue
    add x30, x30, :lo12:native_aether_continue
    cbz x0, .Laether_empty
    b native_condition_evaluate
.Laether_empty:
    b native_aether_continue
.global diein_condition_gate
diein_condition_gate:
    adrp x30, native_diein_continue
    add x30, x30, :lo12:native_diein_continue
    cbz x0, .Ldiein_empty
    b native_condition_evaluate
.Ldiein_empty:
    mov w24, wzr
    mov w0, #1
    b native_diein_continue
.global byd_registry_gate
byd_registry_gate:
    mov x16, x30
    tbnz w0, #0, .Lbyd_owned
    ldr w8, [x19, #0x124]
    cmp w8, #3
    b.ne .Lbyd_missing
    ldrsw x8, [x19, #0x110]
    cmp x8, #0
    b.gt .Lbyd_owned
.Lbyd_missing:
    mov w19, wzr
    mov x30, x16
    b native_byd_continue
.Lbyd_owned:
    mov w19, #1
    mov x30, x16
    b native_byd_continue
.p2align 4
.global class4_predicate_gate
class4_predicate_gate:
    mov w20, #1
    b native_class4_cleanup

.p2align 2
.global sprite_create_overlay_safe
.type sprite_create_overlay_safe,%function
sprite_create_overlay_safe:
    sub sp, sp, #0x30
    str x19, [sp, #0x18]
    stp x29, x30, [sp, #0x20]
    add x29, sp, #0x20

    bl native_sprite_create
    cbnz x0, .Lsco_done

    stp xzr, xzr, [sp]
    str xzr, [sp, #0x10]
    mov x0, sp
    adr x1, .Lstr_overlay_fallback
    bl native_string_assign_cstr

    mov x0, sp
    bl native_sprite_create
    mov x19, x0

    ldrb w8, [sp]
    tbz w8, #0, .Lsco_ret_fallback
    ldr x0, [sp, #0x10]
    bl native_operator_delete

.Lsco_ret_fallback:
    mov x0, x19

.Lsco_done:
    ldp x29, x30, [sp, #0x20]
    ldr x19, [sp, #0x18]
    add sp, sp, #0x30
    ret

.Lstr_overlay_fallback:
    .asciz "img/songselect/append_overlay_backshape.png"
    .p2align 2

.section .note.GNU-stack,"",%progbits
