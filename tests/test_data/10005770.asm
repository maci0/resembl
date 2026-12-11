; ---- 10005770 ----
?_0527:
    push esi
    mov esi, dword [esp+8H]
    test esi, esi
    jz ?_0529
    mov eax, dword [esi+1CH]
    test eax, eax
    jz ?_0529
    mov ecx, dword [esi+24H]
    test ecx, ecx
    jz ?_0529
    mov eax, dword [eax+14H]
    test eax, eax
    jz ?_0528
    push esi
    push eax
    call ?_0430
    add esp, 8
?_0528: mov eax, dword [esi+1CH]
    mov ecx, dword [esi+28H]
    push eax
    push ecx
    call near [esi+24H]
    add esp, 8
    mov dword [esi+1CH], 0
    xor eax, eax
    pop esi
    ret
