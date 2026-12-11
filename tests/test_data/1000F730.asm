; ---- 1000F730 ----
?_1758:
    mov eax, dword [?_5380]
    push ebx
    push ebp
    push esi
    push edi
    mov edi, dword [esp+14H]
    xor ebp, ebp
    mov dword [edi+1FH], eax
    call ?_3297
    push eax
    mov dword [edi+23H], eax
    call ?_3028
    mov ecx, dword [edi+10H]
    push ecx
    push 1
    push 1
    call ?_2609
    mov ebx, eax
    add esp, 16
    test ebx, ebx
    jnz ?_1759
    push 1
    push ?_5327
    push 19770
    jmp ?_1760
?_1759: mov edx, dword [edi+19H]
    push edx
    call ?_2817
    mov esi, eax
    mov eax, dword [edi+14H]
    add esp, 4
    cmp eax, -1
    jz ?_1761
    push eax
    push 1
    push 1
    call ?_2609
    mov ebp, eax
    add esp, 12
    test ebp, ebp
    jnz ?_1762
    push 1
    push ?_5326
    push 19792
?_1760: push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop edi
    pop esi
    pop ebp
    pop ebx
    ret
?_1761: test esi, esi
    jz ?_1763
    mov ebp, dword [esi+170H]
?_1762: test esi, esi
    jz ?_1763
    mov eax, dword [esi+16CH]
    test eax, eax
    jz ?_1764
?_1763: mov al, byte [edi+1DH]
    mov cl, byte [edi+1EH]
    push ebp
    xor edx, edx
    mov dl, byte [edi+18H]
    push eax
    push ecx
    push 18
    push edx
    push 6
    call ?_2368
    add esp, 24
    mov esi, eax
?_1764: test esi, esi
    jnz ?_1766
    mov eax, dword [esp+18H]
    test eax, eax
    jz ?_1765
    mov byte [eax], 2
    mov byte [eax+1H], 1
    mov dword [eax+6H], esi
?_1765: pop edi
    pop esi
    pop ebp
    mov eax, 2
    pop ebx
    ret
