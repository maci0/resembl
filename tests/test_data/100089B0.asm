; ---- 100089B0 ----
?_0874:
    push esi
    mov esi, dword [esp+8H]
    push edi
    push esi
    call ?_0871
    mov eax, dword [esp+1CH]
    add esp, 4
    test eax, eax
    mov eax, dword [esp+14H]
    mov dword [esi+16ACH], 8
    jz ?_0875
    mov ecx, dword [esi+14H]
    mov edx, dword [esi+8H]
    mov byte [ecx+edx], al
    mov edx, dword [esi+14H]
    mov edi, dword [esi+8H]
    inc edx
    mov dword [esi+14H], edx
    mov ecx, edx
    xor edx, edx
    mov dl, ah
    mov byte [ecx+edi], dl
    mov ecx, dword [esi+14H]
    mov edi, dword [esi+8H]
    mov dl, al
    inc ecx
    not dl
    mov dword [esi+14H], ecx
    mov byte [ecx+edi], dl
    mov edi, dword [esi+14H]
    mov ecx, eax
    not ecx
    xor edx, edx
    inc edi
    mov dl, ch
    mov ecx, dword [esi+8H]
    mov dword [esi+14H], edi
    mov byte [edi+ecx], dl
    mov ecx, dword [esi+14H]
    inc ecx
    mov dword [esi+14H], ecx
?_0875: mov edx, eax
    dec eax
    test edx, edx
    jz ?_0877
    lea ecx, [eax+1H]
    mov eax, dword [esp+10H]
    push ebx
?_0876: mov edx, dword [esi+14H]
    mov edi, dword [esi+8H]
    mov bl, byte [eax]
    mov byte [edx+edi], bl
    mov ebx, dword [esi+14H]
    inc ebx
    inc eax
    dec ecx
    mov dword [esi+14H], ebx
    jnz ?_0876
    pop ebx
?_0877: pop edi
    pop esi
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
?_0878: push esi
    mov esi, dword [esp+8H]
    test esi, esi
    jnz ?_0879
    mov eax, 4294967194
    pop esi
    ret
