; ---- 10014B5B ----
?_2277:
    mov eax, ?_5761
?_2278: mov ecx, dword [eax]
    test cl, 01H
    jz ?_2279
    test ch, 02H
    jz ?_2279
    cmp eax, edi
    jz ?_2279
    mov ecx, dword [eax+264218H]
    mov edx, dword [esi+0CH]
    cmp ecx, edx
    jz ?_2280
?_2279: add eax, 2507364
    cmp eax, ?_5770
    jl ?_2278
    jmp ?_2281
?_2280: mov edx, dword [edi+264218H]
    mov dword [esi+0CH], edx
?_2281: mov eax, dword [edi+264210H]
    add edi, 2507276
    mov ecx, 21
    mov dword [esi+4H], eax
    rep movsd
    movsw
    movsb
    mov esi, ?_5761
?_2282: mov eax, dword [esi]
    test al, 01H
    jz ?_2283
    test ah, 02H
    jz ?_2283
    push ebx
    push esi
    call ?_1110
    add esp, 8
    cmp eax, -1
    jz ?_2284
?_2283: add esi, 2507364
    cmp esi, ?_5770
    jl ?_2282
    pop edi
    pop esi
    xor eax, eax
    pop ebx
    ret
