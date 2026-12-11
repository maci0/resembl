; ---- 100103C3 ----
?_1876:
    mov ecx, dword [edi+10H]
    lea eax, [edi+10H]
    cmp ecx, 1632857427
    ja ?_1880
    jz ?_1879
    cmp ecx, 1181315653
    jz ?_1878
    cmp ecx, 1631810387
    jz ?_1877
    cmp ecx, 1632850531
    jnz ?_1881
    mov ecx, dword [esi+16CH]
    mov edx, dword [ecx+65H]
    push edx
    push eax
    call ?_1301
    add esp, 8
    xor eax, eax
    pop edi
    pop esi
    ret
?_1877: mov ecx, dword [esi+16CH]
    mov edx, dword [ecx+65H]
    push edx
    push eax
    call ?_1286
    add esp, 8
    xor eax, eax
    pop edi
    pop esi
    ret
?_1878: mov esi, dword [esi+16CH]
    push esi
    mov ecx, dword [esi+65H]
    push ecx
    push eax
    call ?_1307
    add esp, 12
    xor eax, eax
    pop edi
    pop esi
    ret
?_1879: mov edx, dword [esi+16CH]
    mov ecx, dword [edx+65H]
    push ecx
    push eax
    call ?_1304
    add esp, 8
    xor eax, eax
    pop edi
    pop esi
    ret
?_1880: cmp ecx, 1633772626
    jz ?_1883
    cmp ecx, 1634952274
    jz ?_1882
?_1881: pop edi
    mov eax, 4294967293
    pop esi
    ret
?_1882: mov esi, dword [esi+16CH]
    push esi
    mov edx, dword [esi+65H]
    push edx
    push eax
    call ?_1297
    add esp, 12
    xor eax, eax
    pop edi
    pop esi
    ret
