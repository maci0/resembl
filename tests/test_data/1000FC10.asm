; ---- 1000FC10 ----
?_1799:
    push esi
    push edi
    mov edi, dword [esp+10H]
    test edi, edi
    jz ?_1800
    mov byte [edi], 2
    mov byte [edi+1H], 0
    mov dword [edi+6H], 0
?_1800: mov esi, dword [esp+0CH]
    mov eax, dword [esi+10H]
    cmp eax, 1668048242
    jnz ?_1803
    mov eax, dword [esi+18H]
    push eax
    push 1
    push 1
    call ?_2609
    add esp, 12
    test eax, eax
    jnz ?_1801
    pop edi
    pop esi
    mov eax, 1
    ret
?_1801: mov ecx, dword [eax+5DH]
    push 300
    push 0
    push 6
    push 2
    push ecx
    call ?_2482
    add esp, 20
    test eax, eax
    jnz ?_1802
    pop edi
    pop esi
    mov eax, 1
    ret
?_1802: mov edx, dword [?_5628]
    mov esi, dword [eax+28H]
    sub edx, esi
    cmp edx, 1
    jle ?_1809
    or ecx, 0FFFFFFFFH
    mov dword [eax+1CH], ecx
    mov dword [eax+20H], ecx
    mov dword [eax+24H], ecx
    mov ecx, dword [?_5628]
    dec ecx
    mov dword [eax+28H], ecx
    jmp ?_1811
?_1803: cmp eax, 1651865888
    jne ?_1811
    mov edx, dword [esi+14H]
    push edx
    call ?_2817
    add esp, 4
    test eax, eax
    jnz ?_1804
    pop edi
    pop esi
    mov eax, 1
    ret
?_1804: mov eax, dword [esi+18H]
    push eax
    push 1
    push 1
    call ?_2609
    add esp, 12
    test eax, eax
    jnz ?_1805
    pop edi
    pop esi
    mov eax, 1
    ret
?_1805: mov ecx, dword [eax+5DH]
    push 300
    push 0
    push 6
    push 2
    push ecx
    call ?_2482
    add esp, 20
    test eax, eax
    jnz ?_1806
    pop edi
    pop esi
    mov eax, 1
    ret
?_1806: mov esi, dword [esi+1CH]
    xor ecx, ecx
    lea edx, [eax+1CH]
?_1807: cmp dword [edx], esi
    jz ?_1808
    inc ecx
    add edx, 4
    cmp ecx, 3
    jl ?_1807
    pop edi
    pop esi
    mov eax, 1
    ret
?_1808: cmp ecx, 3
    jl ?_1810
?_1809: pop edi
    pop esi
    mov eax, 1
    ret
?_1810: mov dword [eax+ecx*4+1CH], -1
?_1811: test edi, edi
    jz ?_1812
    mov byte [edi], 1
?_1812: pop edi
    pop esi
    xor eax, eax
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
