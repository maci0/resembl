; ---- 1000FE63 ----
?_1824:
    cmp eax, 1668048242
    jne ?_1817
    mov edx, dword [ebp+18H]
    push edx
    push 1
    push 1
    call ?_2609
    add esp, 12
    test eax, eax
    je ?_1817
    mov cx, word [eax+27H]
    cmp cx, -1
    jz ?_1825
    and ecx, 0FFFFH
    lea ecx, [ecx+ecx*2]
    lea ecx, [ecx+ecx*4]
    lea ecx, [ecx+ecx*8]
    lea ecx, [?_5632+ecx*4]
    test ecx, ecx
    jz ?_1825
    cmp ecx, dword [?_5547]
    jz ?_1825
    mov dl, byte [ecx+8H]
    test dl, dl
    jz ?_1825
    cmp byte [ecx+2H], 15
    jne ?_1817
?_1825: mov edx, dword [eax+5DH]
    push 301
    push 0
    push 6
    push 2
    push edx
    call ?_2482
    add esp, 20
    test eax, eax
    je ?_1817
    test edi, edi
    jz ?_1826
    mov byte [edi], 1
?_1826: add eax, 28
    mov ecx, 4
?_1827: mov edx, dword [eax]
    mov esi, dword [ebp+14H]
    cmp edx, esi
    jnz ?_1828
    mov dword [eax], -1
?_1828: add eax, 4
    dec ecx
    jnz ?_1827
    pop edi
    pop esi
    xor eax, eax
    pop ebp
    ret
    nop
    nop
    nop
