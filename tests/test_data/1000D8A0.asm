; ---- 1000D8A0 ----
?_1501:
    mov eax, dword [?_5380]
    push esi
    mov esi, dword [esp+8H]
    mov dword [esi+18H], eax
    mov eax, dword [esi+14H]
    cmp eax, -1
    jz ?_1502
    push eax
    push esi
    call ?_1389
    mov ecx, dword [esi+1DH]
    xor edx, edx
    mov dl, byte [esi+1CH]
    push ecx
    mov ecx, edx
    mov dword [esi+14H], eax
    shl ecx, 6
    sub ecx, edx
    lea edx, [ecx+ecx*2]
    xor ecx, ecx
    mov cx, word [?_5672+edx*4]
    push ecx
    push eax
    call ?_2579
    add esp, 20
?_1502: mov eax, dword [esi+10H]
    cmp eax, -1
    jz ?_1503
    push eax
    push esi
    call ?_1389
    mov edx, dword [esi+1DH]
    mov dword [esi+10H], eax
    push edx
    xor edx, edx
    mov dl, byte [esi+1CH]
    mov ecx, edx
    shl ecx, 6
    sub ecx, edx
    xor edx, edx
    lea ecx, [ecx+ecx*2]
    mov dx, word [?_5672+ecx*4]
    push edx
    push eax
    call ?_2564
    add esp, 20
?_1503: mov eax, dword [esp+0CH]
    pop esi
    test eax, eax
    jz ?_1504
    mov byte [eax], 1
?_1504: xor eax, eax
    ret
    nop
    nop
