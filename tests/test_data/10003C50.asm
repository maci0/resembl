; ---- 10003C50 ----
?_0329:
    push esi
    mov esi, dword [esp+8H]
    push edi
    push esi
    call ?_0287
    push esi
    mov edi, eax
    call ?_0287
    shl eax, 8
    push esi
    add edi, eax
    call ?_0287
    shl eax, 16
    push esi
    add edi, eax
    call ?_0287
    add esp, 16
    cmp eax, -1
    jnz ?_0330
    mov dword [esi+38H], -3
?_0330: shl eax, 24
    add eax, edi
    pop edi
    pop esi
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
?_0331: push esi
    mov esi, dword [esp+8H]
    test esi, esi
    jnz ?_0332
    mov eax, 4294967294
    pop esi
    ret
