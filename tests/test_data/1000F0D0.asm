; ---- 1000F0D0 ----
?_1708:
    push ecx
    push esi
    push edi
    mov edi, dword [esp+14H]
    test edi, edi
    jz ?_1709
    mov byte [edi], 2
?_1709: mov esi, dword [esp+10H]
    lea ecx, [esp+8H]
    lea edx, [esp+14H]
    mov eax, dword [esi+10H]
    push eax
    push ecx
    lea eax, [esp+18H]
    push edx
    push eax
    call ?_2425
    mov eax, dword [esp+20H]
    add esp, 16
    test eax, eax
    jz ?_1712
    mov ecx, dword [esi+14H]
    cmp ecx, -1
    jnz ?_1710
    mov ecx, dword [esi+18H]
    add eax, 93
    push ecx
    jmp ?_1713
?_1710: mov edx, dword [eax+5DH]
    push ecx
    push 1
    push 6
    push 2
    push edx
    call ?_2482
    add esp, 20
    mov dword [esp+14H], eax
    test eax, eax
    jz ?_1711
    mov ecx, dword [esi+18H]
    add eax, 20
    push ecx
    jmp ?_1713
?_1711: pop edi
    mov eax, 4294967294
    pop esi
    pop ecx
    ret
?_1712: mov eax, dword [esp+8H]
    test eax, eax
    jz ?_1714
    mov edx, dword [esi+18H]
    add eax, 376
    push edx
?_1713: push eax
    call ?_2512
    add esp, 8
    test eax, eax
    jz ?_1715
    pop edi
    pop esi
    pop ecx
    ret
?_1714: mov eax, dword [esp+14H]
    test eax, eax
    jz ?_1717
    mov ecx, dword [esi+18H]
    add eax, 20
    push ecx
    push eax
    call ?_2512
    add esp, 8
    test eax, eax
    jnz ?_1718
?_1715: test edi, edi
    jz ?_1716
    mov byte [edi], 1
?_1716: pop edi
    xor eax, eax
    pop esi
    pop ecx
    ret
?_1717: or eax, 0FFFFFFFFH
?_1718: pop edi
    pop esi
    pop ecx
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
