; ---- 1000D110 ----
?_1446:
    push esi
    mov esi, dword [esp+8H]
    mov eax, dword [esi+10H]
    cmp eax, 1785686382
    jnz ?_1451
    mov eax, dword [esi+18H]
    push eax
    push 1
    push 1
    call ?_2609
    add esp, 12
    test eax, eax
    jz ?_1449
    mov ecx, dword [eax+5DH]
    push 301
    push 0
    push 6
    push 2
    push ecx
    call ?_2482
    add esp, 20
    test eax, eax
    jz ?_1449
    mov esi, dword [esi+14H]
    lea edx, [eax+1CH]
    xor ecx, ecx
    mov eax, edx
?_1447: cmp dword [eax], esi
    jz ?_1449
    inc ecx
    add eax, 4
    cmp ecx, 4
    jl ?_1447
    xor eax, eax
    mov ecx, edx
?_1448: cmp dword [ecx], -1
    jz ?_1450
    inc eax
    add ecx, 4
    cmp eax, 4
    jl ?_1448
?_1449: mov eax, 1
    pop esi
    ret
?_1450: cmp eax, 4
    jge ?_1449
    xor eax, eax
    pop esi
    ret
