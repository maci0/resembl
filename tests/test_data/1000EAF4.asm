; ---- 1000EAF4 ----
?_1648:
    mov eax, dword [esp+10H]
    test eax, eax
    jnz ?_1649
    mov eax, dword [esp+4H]
    test eax, eax
    jnz ?_1649
    mov eax, dword [esp+8H]
?_1649: mov ecx, dword [esi+14H]
    add eax, ecx
    mov ecx, dword [esi+18H]
    dec ecx
    jz ?_1651
    dec ecx
    jz ?_1650
    sub ecx, 2
    jnz ?_1652
    mov ecx, dword [esi+20H]
    mov edx, dword [eax]
    not ecx
    and edx, ecx
    mov dword [eax], edx
    mov ecx, edx
    mov edx, dword [esi+1CH]
    or edx, ecx
    mov dword [eax], edx
    jmp ?_1652
?_1650: mov cx, word [esi+20H]
    not cx
    and word [eax], cx
    mov cx, word [eax]
    mov dx, word [esi+1CH]
    or dx, cx
    mov word [eax], dx
    jmp ?_1652
?_1651: mov cl, byte [esi+20H]
    mov dl, byte [eax]
    not cl
    and dl, cl
    mov byte [eax], dl
    mov cl, dl
    mov dl, byte [esi+1CH]
    or dl, cl
    mov byte [eax], dl
?_1652: mov eax, dword [esp+14H]
    test eax, eax
    jz ?_1653
    mov byte [eax], 1
?_1653: xor eax, eax
    pop esi
    add esp, 8
    ret
