; ---- 1000A490 ----
?_1073:
    push esi
    mov esi, dword [esp+8H]
    mov eax, dword [esi]
    test ah, 01H
    jne ?_1076
    xor eax, eax
    xor ecx, ecx
    mov ax, word [esi+14CH]
    mov cx, word [esi+0B2H]
    sub ecx, eax
    push 0
    lea edx, [eax+esi+0B1H]
    mov eax, dword [esi+14H]
    push ecx
    push edx
    push eax
    call near [imp_WS2_32_Ordinal_19]
    test eax, eax
    jnz ?_1074
    call near [imp_GetTickCount]
    cmp dword [esi+150H], eax
    jnc ?_1076
    push 1
    push ?_5225
    push 1423
    push ?_5209
    call ?_0267
    push esi
    call ?_1064
    add esp, 20
    or eax, 0FFFFFFFFH
    pop esi
    ret
?_1074: cmp eax, -1
    jnz ?_1075
    call near [imp_WS2_32_Ordinal_111]
    cmp eax, 10035
    jz ?_1076
    push esi
    call ?_1064
    add esp, 4
    or eax, 0FFFFFFFFH
    pop esi
    ret
?_1075: test eax, eax
    jle ?_1076
    add word [esi+14CH], ax
    call near [imp_GetTickCount]
    mov cx, word [esi+14CH]
    add eax, 300000
    cmp cx, word [esi+0B2H]
    mov dword [esi+150H], eax
    jnz ?_1076
    mov eax, dword [esi]
    mov word [esi+14CH], 0
    or ah, 01H
    mov dword [esi], eax
?_1076: xor eax, eax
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
