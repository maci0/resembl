; ---- 1000D841 ----
?_1498:
    mov eax, dword [esi+10H]
    cmp eax, -1
    jz ?_1499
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
    test eax, eax
    jnz ?_1499
    mov eax, 1
    pop esi
    ret
