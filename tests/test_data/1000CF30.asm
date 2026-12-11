; ---- 1000CF30 ----
?_1432:
    sub esp, 8
    push esi
    mov esi, dword [esp+10H]
    mov eax, dword [esi+10H]
    push eax
    push esi
    call ?_1389
    lea ecx, [esp+0CH]
    mov dword [esi+10H], eax
    push eax
    lea edx, [esp+14H]
    push ecx
    lea eax, [esp+20H]
    push edx
    push eax
    call ?_2425
    add esp, 24
    test eax, eax
    jnz ?_1433
    push 1
    push ?_5275
    push 9485
    jmp ?_1435
?_1433: mov ecx, dword [esp+10H]
    mov eax, dword [esp+4H]
    test ecx, ecx
    jnz ?_1434
    mov ecx, dword [esp+8H]
    test ecx, ecx
    jnz ?_1434
    mov ecx, eax
?_1434: test eax, eax
    jz ?_1436
    mov edx, dword [esi+14H]
    add eax, 456
    add edx, ecx
    cmp edx, eax
    jnz ?_1436
    test dword [esi+1CH], 800000H
    jz ?_1436
    test dword [eax], 800000H
    jz ?_1436
    push 1
    push ?_5274
    push 9523
?_1435: push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop esi
    add esp, 8
    ret
