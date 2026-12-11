; ---- 1000D7F0 ----
?_1497:
    mov eax, dword [?_5380]
    push esi
    mov esi, dword [esp+8H]
    mov dword [esi+18H], eax
    mov eax, dword [esi+14H]
    cmp eax, -1
    jz ?_1498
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
    call ?_2572
    add esp, 20
    test eax, eax
    jnz ?_1498
    mov eax, 1
    pop esi
    ret
