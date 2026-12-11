; ---- 1000FD50 ----
?_1813:
    push ebp
    push esi
    push edi
    mov edi, dword [esp+14H]
    test edi, edi
    jz ?_1814
    mov byte [edi], 2
    mov byte [edi+1H], 0
    mov dword [edi+6H], 0
?_1814: mov ebp, dword [esp+10H]
    mov eax, dword [ebp+10H]
    cmp eax, 1785686382
    jnz ?_1820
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
    mov edi, dword [ebp+14H]
    lea esi, [eax+1CH]
    xor ecx, ecx
    mov edx, esi
?_1815: cmp dword [edx], edi
    jz ?_1817
    inc ecx
    add edx, 4
    cmp ecx, 4
    jl ?_1815
    xor ecx, ecx
    mov edx, esi
?_1816: cmp dword [edx], -1
    jz ?_1818
    inc ecx
    add edx, 4
    cmp ecx, 4
    jl ?_1816
?_1817: pop edi
    pop esi
    mov eax, 1
    pop ebp
    ret
?_1818: cmp ecx, 4
    jge ?_1817
    mov edx, dword [esp+14H]
    test edx, edx
    jz ?_1819
    mov byte [edx], 1
?_1819: mov edx, dword [ebp+14H]
    pop edi
    mov dword [eax+ecx*4+1CH], edx
    pop esi
    xor eax, eax
    pop ebp
    ret
