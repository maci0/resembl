; ---- 1000CB20 ----
?_1393:
    sub esp, 8
    push esi
    mov esi, dword [esp+10H]
    mov eax, dword [esi+14H]
    cmp eax, -1
    je ?_1399
    push eax
    push esi
    call ?_1389
    mov dword [esi+14H], eax
    push eax
    lea eax, [esp+14H]
    lea ecx, [esp+10H]
    push eax
    lea edx, [esp+20H]
    push ecx
    push edx
    call ?_2425
    add esp, 24
    test eax, eax
    jnz ?_1394
    push 1
    push ?_5262
    push 8953
    jmp ?_1398
?_1394: mov eax, dword [esp+10H]
    test eax, eax
    jz ?_1395
    add eax, 93
    jmp ?_1397
?_1395: mov eax, dword [esp+4H]
    test eax, eax
    jz ?_1396
    add eax, 20
    jmp ?_1397
?_1396: mov eax, dword [esp+8H]
    add eax, 376
?_1397: mov cl, byte [esi+1CH]
    mov edx, dword [eax]
    push ecx
    push edx
    call ?_2929
    mov ecx, dword [esi+1DH]
    add esp, 8
    sub eax, ecx
    jns ?_1399
    push 1
    push ?_5261
    push 8987
?_1398: push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop esi
    add esp, 8
    ret
