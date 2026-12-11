; ---- 10015CF0 ----
?_2407:
    sub esp, 12
    push esi
    push edi
    xor esi, esi
?_2408: mov eax, dword [?_5669]
    cmp word [esi+eax], 0
    je ?_2413
    mov eax, dword [esi+eax+6H]
    lea ecx, [esp+10H]
    push eax
    lea edx, [esp+10H]
    push ecx
    lea eax, [esp+10H]
    push edx
    push eax
    call ?_2425
    mov eax, dword [esp+18H]
    add esp, 16
    test eax, eax
    jz ?_2409
    add eax, 93
    jmp ?_2411
?_2409: mov eax, dword [esp+0CH]
    test eax, eax
    jz ?_2410
    add eax, 20
    jmp ?_2411
?_2410: mov eax, dword [esp+10H]
    test eax, eax
    jz ?_2412
    add eax, 376
?_2411: test eax, eax
    jz ?_2412
    mov edx, dword [?_5669]
    xor ecx, ecx
    mov cx, word [esi+edx]
    push ecx
    push eax
    call ?_2502
    add esp, 8
    jmp ?_2413
?_2412: mov eax, dword [?_5669]
    lea ecx, [esi+eax]
    push ecx
    call ?_2511
    mov edx, dword [?_5669]
    add esp, 4
    mov word [esi+edx], 0
    mov eax, dword [?_5539]
    dec eax
    mov dword [?_5539], eax
?_2413: add esi, 67
    cmp esi, 1372696
    jl ?_2408
    mov edi, dword [?_5669]
    mov ecx, 343174
    xor eax, eax
    rep stosd
    pop edi
    pop esi
    add esp, 12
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
    nop
    nop
