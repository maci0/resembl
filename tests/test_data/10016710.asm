; ---- 10016710 ----
?_2520:
    push esi
    push edi
    mov edi, dword [esp+0CH]
    test edi, edi
    jz ?_2523
    mov esi, dword [edi]
    test esi, esi
    jnz ?_2521
    pop edi
    or eax, 0FFFFFFFFH
    pop esi
    ret
?_2521: mov eax, dword [esi+3FH]
    mov dword [edi], eax
    mov ecx, dword [esi+14H]
    lea eax, [esi+14H]
    test ecx, ecx
    jz ?_2522
    push eax
    call ?_2520
    add esp, 4
?_2522: push esi
    call ?_2511
    mov esi, dword [edi]
    add esp, 4
    test esi, esi
    jnz ?_2521
?_2523: pop edi
    xor eax, eax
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
