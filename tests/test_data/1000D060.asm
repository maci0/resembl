; ---- 1000D060 ----
?_1441:
    push esi
    mov esi, dword [esp+8H]
    mov eax, dword [esi+10H]
    cmp eax, 1668048242
    jnz ?_1442
    mov eax, dword [esi+18H]
    push eax
    push 1
    push 1
    call ?_2609
    add esp, 12
    test eax, eax
    jz ?_1444
    mov ecx, dword [eax+5DH]
    push 300
    push 0
    push 6
    push 2
    push ecx
    call ?_2482
    add esp, 20
    test eax, eax
    jz ?_1444
    mov edx, dword [?_5628]
    mov esi, dword [eax+28H]
    sub edx, esi
    xor eax, eax
    cmp edx, 1
    pop esi
    setle al
    ret
?_1442: cmp eax, 1651865888
    jnz ?_1444
    mov eax, dword [esi+18H]
    push eax
    push 1
    push 1
    call ?_2609
    add esp, 12
    test eax, eax
    jz ?_1444
    mov ecx, dword [eax+5DH]
    push 300
    push 0
    push 6
    push 2
    push ecx
    call ?_2482
    add esp, 20
    test eax, eax
    jz ?_1444
    mov esi, dword [esi+1CH]
    xor ecx, ecx
    add eax, 28
?_1443: cmp dword [eax], esi
    jz ?_1445
    inc ecx
    add eax, 4
    cmp ecx, 3
    jl ?_1443
?_1444: mov eax, 1
    pop esi
    ret
