; ---- 1000E530 ----
?_1585:
    sub esp, 8
    push ebx
    push esi
    mov esi, dword [esp+14H]
    push edi
    mov eax, dword [esi+14H]
    push eax
    push esi
    call ?_1389
    lea ecx, [esp+18H]
    mov dword [esi+14H], eax
    push eax
    lea edx, [esp+24H]
    push ecx
    lea eax, [esp+1CH]
    push edx
    push eax
    call ?_2425
    add esp, 24
    test eax, eax
    jnz ?_1586
    push 8
    push ?_5308
    push 12449
    jmp ?_1599
?_1586: mov eax, dword [esp+0CH]
    test eax, eax
    jz ?_1587
    lea ebx, [eax+5DH]
    jmp ?_1589
?_1587: mov eax, dword [esp+18H]
    test eax, eax
    jz ?_1588
    lea ebx, [eax+14H]
    jmp ?_1589
?_1588: mov ecx, dword [esp+10H]
    lea ebx, [ecx+178H]
?_1589: mov edx, dword [esi+10H]
    push edx
    push esi
    call ?_1389
    mov dword [esi+10H], eax
    push eax
    lea eax, [esp+1CH]
    lea ecx, [esp+24H]
    push eax
    lea edx, [esp+1CH]
    push ecx
    push edx
    call ?_2425
    add esp, 24
    test eax, eax
    jnz ?_1590
    push 1
    push ?_5307
    push 12477
    jmp ?_1599
?_1590: mov eax, dword [esp+0CH]
    test eax, eax
    jz ?_1591
    lea edi, [eax+5DH]
    jmp ?_1593
?_1591: mov eax, dword [esp+18H]
    test eax, eax
    jz ?_1592
    lea edi, [eax+14H]
    jmp ?_1593
?_1592: mov eax, dword [esp+10H]
    lea edi, [eax+178H]
?_1593: mov ecx, dword [esi+18H]
    push ecx
    push esi
    call ?_1389
    mov dword [esi+18H], eax
    mov ecx, dword [ebx]
    add esp, 8
    xor edx, edx
    test ecx, ecx
    mov dword [esp+18H], ecx
    jz ?_1598
?_1594: cmp dword [ecx+2H], eax
    jz ?_1595
    mov edx, ecx
    mov ecx, dword [ecx+3FH]
    test ecx, ecx
    mov dword [esp+18H], ecx
    jnz ?_1594
    jmp ?_1598
?_1595: test edx, edx
    jnz ?_1596
    mov edx, dword [ecx+3FH]
    mov dword [ebx], edx
    jmp ?_1597
?_1596: mov eax, dword [ecx+3FH]
    mov dword [edx+3FH], eax
?_1597: mov eax, dword [esp+18H]
    test eax, eax
    jnz ?_1600
?_1598: push 8
    push ?_5306
    push 12537
?_1599: push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop edi
    pop esi
    pop ebx
    add esp, 8
    ret
