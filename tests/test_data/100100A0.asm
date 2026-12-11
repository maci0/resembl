; ---- 100100A0 ----
?_1847:
    push ebx
    mov ebx, dword [esp+8H]
    push esi
    push edi
    mov eax, dword [ebx+10H]
    push eax
    call ?_2817
    mov edi, eax
    add esp, 4
    test edi, edi
    jz ?_1851
    mov esi, dword [ebx+14H]
    test esi, esi
    jl ?_1851
    cmp esi, 4
    jg ?_1851
    mov edx, dword [ebx+18H]
    xor ecx, ecx
    mov cl, byte [esi+edi+80H]
    add edx, ecx
    mov dword [esp+10H], edx
    fild dword [esp+10H]
    fcom dword [?_4911]
    fnstsw ax
    test ah, 01H
    jz ?_1848
    fcom dword [?_4921]
    fnstsw ax
    test ah, 41H
    jnz ?_1849
?_1848: fcom dword [?_4911]
    fnstsw ax
    test ah, 01H
    jnz ?_1850
    fstp st0
    fld dword [?_4911]
    call ?_3298
    mov byte [esi+edi+80H], al
    pop edi
    pop esi
    xor eax, eax
    pop ebx
    ret
?_1849: fstp st0
    fld dword [?_4921]
?_1850: call ?_3298
    mov byte [esi+edi+80H], al
    pop edi
    pop esi
    xor eax, eax
    pop ebx
    ret
