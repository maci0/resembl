; ---- 1000D460 ----
?_1478:
    mov eax, dword [?_5380]
    push esi
    mov esi, dword [esp+8H]
    mov dword [esi+10H], eax
    call ?_3297
    push eax
    mov dword [esi+26H], eax
    call ?_3028
    mov eax, dword [esi+1FH]
    add esp, 4
    cmp eax, -1
    jnz ?_1480
    xor eax, eax
?_1479: xor ecx, ecx
    xor edx, edx
    mov cl, byte [esi+25H]
    mov dl, byte [esi+24H]
    push ecx
    xor ecx, ecx
    mov cl, byte [esi+23H]
    push edx
    mov dx, word [esi+1DH]
    push ecx
    mov ecx, dword [esi+15H]
    push eax
    mov eax, dword [esi+19H]
    push edx
    xor edx, edx
    push eax
    mov dl, byte [esi+14H]
    push ecx
    push edx
    call ?_2844
    and eax, 0FFFFH
    add esp, 32
    cmp eax, 65535
    jnz ?_1481
    push 1
    push ?_5282
    push 10391
    push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop esi
    ret
?_1480: push eax
    push esi
    call ?_1389
    push eax
    push 1
    push 1
    mov dword [esi+1FH], eax
    call ?_2609
    add esp, 20
    test eax, eax
    jnz ?_1479
    push 1
    push ?_5281
    push 10377
    push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop esi
    ret
