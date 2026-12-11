; ---- 1000F980 ----
?_1779:
    mov eax, dword [?_5380]
    push ebp
    push esi
    mov esi, dword [esp+0CH]
    push edi
    mov dword [esi+10H], eax
    call ?_3297
    mov ebp, dword [esp+14H]
    mov dword [esi+22H], eax
    test ebp, ebp
    jz ?_1780
    mov byte [ebp], 2
    mov byte [ebp+1H], 1
    mov dword [ebp+6H], 0
?_1780: mov ecx, dword [esi+22H]
    push ecx
    call ?_3028
    mov eax, dword [esi+17H]
    add esp, 4
    cmp eax, -1
    jz ?_1781
    push eax
    push esi
    call ?_1389
    push eax
    push 1
    push 1
    mov dword [esi+17H], eax
    call ?_2609
    add esp, 20
    test eax, eax
    jnz ?_1781
    push 1
    push ?_5329
    push 21062
    jmp ?_1782
?_1781: xor edx, edx
    xor eax, eax
    mov dl, byte [esi+20H]
    mov al, byte [esi+1FH]
    push 0
    push edx
    push eax
    push 0
    xor ecx, ecx
    push 20
    mov cl, byte [esi+14H]
    push -1
    push -1
    push ecx
    call ?_2844
    mov di, ax
    add esp, 32
    and edi, 0FFFFH
    cmp edi, 65535
    jnz ?_1783
    push 1
    push ?_5328
    push 21082
?_1782: push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop edi
    pop esi
    pop ebp
    ret
