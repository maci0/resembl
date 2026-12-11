; ---- 1000D187 ----
?_1451:
    cmp eax, 1818583414
    jnz ?_1454
    mov edx, dword [esi+18H]
    push edx
    push 1
    push 1
    call ?_2609
    add esp, 12
    test eax, eax
    jz ?_1449
    mov eax, dword [eax+5DH]
    push 301
    push 0
    push 6
    push 2
    push eax
    call ?_2482
    add esp, 20
    test eax, eax
    jz ?_1449
    mov esi, dword [esi+14H]
    xor ecx, ecx
    add eax, 28
?_1452: cmp dword [eax], esi
    jz ?_1453
    inc ecx
    add eax, 4
    cmp ecx, 4
    jl ?_1452
    mov eax, 1
    pop esi
    ret
?_1453: cmp ecx, 4
    jge ?_1449
    xor eax, eax
    pop esi
    ret
