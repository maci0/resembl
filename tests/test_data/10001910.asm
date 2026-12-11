; ---- 10001910 ----
?_0058:
    push esi
    mov esi, dword [esp+8H]
    test esi, esi
    push edi
    je ?_0064
    mov eax, dword [esi+1CH]
    test eax, eax
    je ?_0064
    mov edi, dword [eax+4H]
    cmp edi, 42
    jz ?_0059
    cmp edi, 113
    jz ?_0059
    cmp edi, 666
    jnz ?_0064
?_0059: mov eax, dword [eax+8H]
    test eax, eax
    jz ?_0060
    push eax
    mov eax, dword [esi+28H]
    push eax
    call near [esi+24H]
    add esp, 8
?_0060: mov ecx, dword [esi+1CH]
    mov eax, dword [ecx+3CH]
    test eax, eax
    jz ?_0061
    mov edx, dword [esi+28H]
    push eax
    push edx
    call near [esi+24H]
    add esp, 8
?_0061: mov eax, dword [esi+1CH]
    mov eax, dword [eax+38H]
    test eax, eax
    jz ?_0062
    mov ecx, dword [esi+28H]
    push eax
    push ecx
    call near [esi+24H]
    add esp, 8
?_0062: mov edx, dword [esi+1CH]
    mov eax, dword [edx+30H]
    test eax, eax
    jz ?_0063
    push eax
    mov eax, dword [esi+28H]
    push eax
    call near [esi+24H]
    add esp, 8
?_0063: mov ecx, dword [esi+1CH]
    mov edx, dword [esi+28H]
    push ecx
    push edx
    call near [esi+24H]
    add esp, 8
    xor eax, eax
    cmp edi, 113
    mov dword [esi+1CH], 0
    setne al
    dec eax
    pop edi
    and al, 0FFFFFFFDH
    pop esi
    ret
