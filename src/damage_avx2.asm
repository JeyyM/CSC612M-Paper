; One 16x16 square. Same totals as damage_c.c.
; rcx = original, rdx = compressed, r8 = row stride in bytes
; r9 = pixel_change out (uint32)
; fifth argument, [rsp+40] at entry = contrast_drop out (int32)
;
; pixel_change is the sum of absolute differences.
; contrast is the sum of absolute deviations from the square mean.
; The mean is the byte sum shifted right by 8.
; contrast_drop is original contrast minus compressed contrast.

bits 64
default rel

section .text
global damage_block_avx2

damage_block_avx2:
    push rbx
    push rsi
    push rdi
    push r12
    push r13
    mov r12, rcx
    mov r13, rdx
    mov rbx, r9
    mov r11, [rsp + 40 + 40] ; past five pushes; entry shadow ends at +40
    sub rsp, 16

    mov dword [rsp + 4], 0 ; pixel change
    mov dword [rsp + 8], 0 ; original sum
    mov dword [rsp + 12], 0 ; compressed sum
    xor r9, r9
    mov rsi, r12
    mov rdi, r13

.pass1:
    vmovdqu xmm1, [rsi]
    vmovdqu xmm2, [rdi]
    vpxor xmm0, xmm0, xmm0

    vpsadbw xmm3, xmm1, xmm2
    vmovq rax, xmm3
    add [rsp + 4], eax
    vpextrq rax, xmm3, 1
    add [rsp + 4], eax

    vpsadbw xmm3, xmm1, xmm0
    vmovq rax, xmm3
    add [rsp + 8], eax
    vpextrq rax, xmm3, 1
    add [rsp + 8], eax

    vpsadbw xmm3, xmm2, xmm0
    vmovq rax, xmm3
    add [rsp + 12], eax
    vpextrq rax, xmm3, 1
    add [rsp + 12], eax

    add rsi, r8
    add rdi, r8
    inc r9
    cmp r9, 16
    jb .pass1

    mov eax, [rsp + 8]
    shr eax, 8
    mov [rsp], al
    mov eax, [rsp + 12]
    shr eax, 8
    mov [rsp + 1], al

    vpbroadcastb xmm5, [rsp]
    vpbroadcastb xmm6, [rsp + 1]

    xor ecx, ecx ; original contrast
    xor edx, edx ; compressed contrast
    xor r9, r9
    mov rsi, r12
    mov rdi, r13

.pass2:
    vmovdqu xmm1, [rsi]
    vmovdqu xmm2, [rdi]
    vpxor xmm0, xmm0, xmm0

    vpmaxub xmm3, xmm1, xmm5
    vpminub xmm4, xmm1, xmm5
    vpsubusb xmm3, xmm3, xmm4
    vpsadbw xmm3, xmm3, xmm0
    vmovq rax, xmm3
    add ecx, eax
    vpextrq rax, xmm3, 1
    add ecx, eax

    vpmaxub xmm3, xmm2, xmm6
    vpminub xmm4, xmm2, xmm6
    vpsubusb xmm3, xmm3, xmm4
    vpsadbw xmm3, xmm3, xmm0
    vmovq rax, xmm3
    add edx, eax
    vpextrq rax, xmm3, 1
    add edx, eax

    add rsi, r8
    add rdi, r8
    inc r9
    cmp r9, 16
    jb .pass2

    mov eax, [rsp + 4]
    mov [rbx], eax
    sub ecx, edx
    mov [r11], ecx

    vzeroupper
    add rsp, 16
    pop r13
    pop r12
    pop rdi
    pop rsi
    pop rbx
    ret
