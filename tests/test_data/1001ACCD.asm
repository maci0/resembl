; ---- 1001ACCD ----
?_3174:
    push ebx
    push esi
    mov esi, dword [esp+0CH]
    xor ebx, ebx
    push edi
    mov eax, dword [esi+0CH]
    mov ecx, eax
    and ecx, 03H
    cmp cl, 2
    jnz ?_3176
    test ax, 108H
    jz ?_3176
    mov eax, dword [esi+8H]
    mov edi, dword [esi]
    sub edi, eax
    test edi, edi
    jle ?_3176
    push edi
    push eax
    push dword [esi+10H]
    call ?_3888
    add esp, 12
    cmp eax, edi
    jnz ?_3175
    mov eax, dword [esi+0CH]
    test al, 0FFFFFF80H
    jz ?_3176
    and al, 0FFFFFFFDH
    mov dword [esi+0CH], eax
    jmp ?_3176
?_3175: or dword [esi+0CH], 20H
    or ebx, 0FFFFFFFFH
?_3176: mov eax, dword [esi+8H]
    and dword [esi+4H], 00H
    mov dword [esi], eax
    pop edi
    mov eax, ebx
    pop esi
    pop ebx
    ret
