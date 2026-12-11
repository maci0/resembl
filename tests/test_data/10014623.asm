; ---- 10014623 ----
?_2235:
    push esi
    push edi
    mov ecx, 9
    xor eax, eax
    lea edi, [esp+0CH]
    rep stosd
    mov dword [esp+0CH], eax
    mov eax, ?_5761
?_2236: mov ecx, dword [eax]
    test cl, 01H
    jz ?_2237
    test ch, 02H
    jz ?_2237
    mov edx, dword [esp+0CH]
    mov ecx, dword [eax+4H]
    mov dword [esp+edx*4+10H], ecx
    mov ecx, dword [esp+0CH]
    inc ecx
    mov dword [esp+0CH], ecx
?_2237: add eax, 2507364
    cmp eax, ?_5770
    jl ?_2236
    mov eax, dword [esp+38H]
    mov ecx, 9
    lea esi, [esp+0CH]
    push eax
    lea edi, [eax+14H]
    push ebx
    rep movsd
    call ?_1110
    add esp, 8
    cmp eax, -1
    pop edi
    pop esi
    jnz ?_2238
    or eax, eax
    pop ebx
    add esp, 36
    ret
