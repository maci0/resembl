; ---- 10014A8F ----
?_2269:
    mov edi, dword [esp+10H]
    or ah, 30H
    mov dword [esi], eax
    mov eax, dword [esi+4H]
    mov dword [edi+14H], eax
    mov eax, dword [esi]
    test ah, 04H
    jz ?_2270
    mov dword [edi+18H], 1
    jmp ?_2271
?_2270: mov dword [edi+18H], 0
?_2271: mov esi, ?_5761
?_2272: mov eax, dword [esi]
    test al, 01H
    jz ?_2273
    test ah, 02H
    jz ?_2273
    push edi
    push esi
    call ?_1110
    add esp, 8
    cmp eax, -1
    jz ?_2274
?_2273: add esi, 2507364
    cmp esi, ?_5770
    jl ?_2272
    pop edi
    xor eax, eax
    pop esi
    ret
