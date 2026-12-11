; ---- 1000FDF5 ----
?_1820:
    cmp eax, 1818583414
    jnz ?_1824
    mov eax, dword [ebp+18H]
    push eax
    push 1
    push 1
    call ?_2609
    add esp, 12
    test eax, eax
    jz ?_1817
    mov ecx, dword [eax+5DH]
    push 301
    push 0
    push 6
    push 2
    push ecx
    call ?_2482
    add esp, 20
    test eax, eax
    jz ?_1817
    mov esi, dword [ebp+14H]
    xor ecx, ecx
    lea edx, [eax+1CH]
?_1821: cmp dword [edx], esi
    jz ?_1822
    inc ecx
    add edx, 4
    cmp ecx, 4
    jl ?_1821
    pop edi
    pop esi
    mov eax, 1
    pop ebp
    ret
?_1822: cmp ecx, 4
    jge ?_1817
    test edi, edi
    jz ?_1823
    mov byte [edi], 1
?_1823: pop edi
    mov dword [eax+ecx*4+1CH], -1
    pop esi
    xor eax, eax
    pop ebp
    ret
