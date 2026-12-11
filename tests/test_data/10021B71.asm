; ---- 10021B71 ----
?_4508:
    mov esi, dword [ebp+8H]
    or ecx, 0FFFFFFFFH
    nop
?_4509: inc ecx
    mov al, byte [esi]
    or al, al
    jz ?_4510
    inc esi
    bt dword [esp], eax
    jnc ?_4509
?_4510: mov eax, ecx
    add esp, 32
    pop esi
    leave
    ret
    int 3
    int 3
    push ebp
    mov ebp, esp
    push esi
    xor eax, eax
    push eax
    push eax
    push eax
    push eax
    push eax
    push eax
    push eax
    push eax
    mov edx, dword [ebp+0CH]
ALIGN 4
?_4511: mov al, byte [edx]
    or al, al
    jz ?_4512
    inc edx
    bts dword [esp], eax
    jmp ?_4511
