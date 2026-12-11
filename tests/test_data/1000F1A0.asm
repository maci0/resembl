; ---- 1000F1A0 ----
?_1719:
    push ecx
    push ebx
    push ebp
    mov eax, dword [?_5528]
    push esi
    mov esi, dword [esp+14H]
    push edi
    mov byte [esp+13H], 2
    xor ebp, ebp
    mov ecx, dword [esi+14H]
    xor ebx, ebx
    push ecx
    push 1
    push 1
    mov dword [esi+10H], eax
    call ?_2609
    mov edi, eax
    add esp, 12
    test edi, edi
    je ?_1725
    xor edx, edx
    mov dx, word [esi+1AH]
    push edx
    call ?_2310
    add esp, 4
    test eax, eax
    jz ?_1720
    mov cl, byte [esi+1CH]
    test cl, cl
    jnz ?_1720
    xor ecx, ecx
    xor edx, edx
    mov cl, byte [eax+42H]
    mov dl, byte [esi+19H]
    xor eax, eax
    push ecx
    mov al, byte [esi+18H]
    mov ecx, dword [edi+71H]
    push edx
    push eax
    push ecx
    call ?_2322
    add esp, 16
    test eax, eax
    jz ?_1721
?_1720: mov ebx, 1
?_1721: mov al, byte [esi+1CH]
    test al, al
    jz ?_1722
    mov ecx, dword [edi+71H]
    xor edx, edx
    mov dl, byte [esi+19H]
    xor eax, eax
    mov al, byte [esi+18H]
    push edx
    push eax
    push ecx
    call ?_2314
    mov ebp, eax
    add esp, 12
    test ebp, ebp
    jz ?_1723
    cmp dword [ebp+10H], -1
    jz ?_1723
    pop edi
    pop esi
    pop ebp
    mov eax, 1
    pop ebx
    pop ecx
    ret
?_1722: cmp dword [esi+1DH], -1
    jz ?_1723
    mov ecx, dword [edi+71H]
    xor edx, edx
    mov dl, byte [esi+19H]
    xor eax, eax
    mov al, byte [esi+18H]
    push edx
    push eax
    push ecx
    call ?_2314
    mov ecx, dword [esp+28H]
    add esp, 12
    test ecx, ecx
    jz ?_1726
    pop edi
    pop esi
    mov dword [ecx+6H], eax
    pop ebp
    mov byte [ecx], 1
    mov byte [ecx+1H], 5
    xor eax, eax
    pop ebx
    pop ecx
    ret
?_1723: test ebx, ebx
    jz ?_1724
    xor edx, edx
    xor eax, eax
    mov dl, byte [esi+1CH]
    mov ax, word [esi+1AH]
    push edx
    xor ecx, ecx
    mov cl, byte [esi+19H]
    xor edx, edx
    mov dl, byte [esi+18H]
    push eax
    mov eax, dword [edi+71H]
    push ecx
    push edx
    push eax
    call ?_2331
    add esp, 20
    mov ebp, eax
?_1724: test ebp, ebp
    jz ?_1725
    mov ecx, dword [edi+1H]
    mov byte [esp+13H], 1
    mov dword [ebp+4H], ecx
    mov al, byte [esi+1CH]
    test al, al
    jz ?_1725
    mov edx, dword [esi+1DH]
    mov dword [ebp+10H], edx
?_1725: mov eax, dword [esp+1CH]
    test eax, eax
    jz ?_1726
    mov cl, byte [esp+13H]
    mov byte [eax+1H], 5
    mov byte [eax], cl
    mov dword [eax+6H], ebp
?_1726: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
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
