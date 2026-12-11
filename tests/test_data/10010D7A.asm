; ---- 10010D7A ----
?_1957:
    mov dl, byte [esi+247H]
    mov ecx, 2
    cmp dl, cl
    jnz ?_1958
    mov esi, dword [ebx+8H]
    mov dword [esp+18H], edi
    mov edi, dword [eax+8H]
    mov ecx, 136
    mov esi, dword [esi+10H]
    mov edx, 8
    mov edi, dword [edi+10H]
    mov ebp, 4
    rep movsd
    mov esi, dword [ebx+0CH]
    mov edi, dword [eax+0CH]
    mov ecx, 136
    mov esi, dword [esi+10H]
    jmp ?_1959
?_1958: mov esi, dword [ebx+8H]
    mov edi, dword [eax+8H]
    mov dword [esp+18H], ecx
    mov ecx, 204
    mov esi, dword [esi+10H]
    mov edi, dword [edi+10H]
    rep movsd
    mov esi, dword [ebx+0CH]
    mov edi, dword [eax+0CH]
    mov ecx, 204
    mov edx, 12
    mov esi, dword [esi+10H]
    mov edi, dword [edi+10H]
    rep movsd
    mov esi, dword [ebx+10H]
    mov edi, dword [eax+10H]
    mov ebp, 6
    mov ecx, 136
    mov esi, dword [esi+10H]
?_1959: mov edi, dword [edi+10H]
    rep movsd
    mov ecx, dword [ebx+8H]
    test ecx, ecx
    jz ?_1961
    test edx, edx
    jle ?_1961
    xor esi, esi
    mov edi, edx
?_1960: mov edx, dword [ebx+8H]
    mov ecx, dword [eax+8H]
    mov edx, dword [esi+edx]
    mov dword [ecx+esi], edx
    mov ecx, dword [ebx+8H]
    mov edx, dword [eax+8H]
    mov ecx, dword [esi+ecx+4H]
    mov dword [edx+esi+4H], ecx
    mov edx, dword [ebx+8H]
    mov ecx, dword [eax+8H]
    mov dx, word [esi+edx+8H]
    mov word [ecx+esi+8H], dx
    mov ecx, dword [ebx+8H]
    mov edx, dword [eax+8H]
    mov cx, word [esi+ecx+0AH]
    mov word [edx+esi+0AH], cx
    mov edx, dword [ebx+8H]
    mov ecx, dword [eax+8H]
    mov dl, byte [esi+edx+0CH]
    mov byte [ecx+esi+0CH], dl
    add esi, 20
    dec edi
    jnz ?_1960
?_1961: mov ecx, dword [ebx+0CH]
    test ecx, ecx
    jz ?_1963
    test ebp, ebp
    jle ?_1963
    xor esi, esi
    mov edi, ebp
?_1962: mov ecx, dword [ebx+0CH]
    mov edx, dword [eax+0CH]
    mov ecx, dword [esi+ecx]
    mov dword [esi+edx], ecx
    mov edx, dword [ebx+0CH]
    mov ecx, dword [eax+0CH]
    mov edx, dword [esi+edx+4H]
    mov dword [esi+ecx+4H], edx
    mov ecx, dword [ebx+0CH]
    mov edx, dword [eax+0CH]
    mov cx, word [esi+ecx+8H]
    mov word [esi+edx+8H], cx
    mov edx, dword [ebx+0CH]
    mov ecx, dword [eax+0CH]
    mov dx, word [esi+edx+0AH]
    mov word [esi+ecx+0AH], dx
    mov ecx, dword [ebx+0CH]
    mov edx, dword [eax+0CH]
    mov cl, byte [esi+ecx+0CH]
    mov byte [esi+edx+0CH], cl
    add esi, 20
    dec edi
    jnz ?_1962
?_1963: mov ecx, dword [ebx+10H]
    test ecx, ecx
    jz ?_1965
    mov edi, dword [esp+18H]
    test edi, edi
    jle ?_1965
    xor esi, esi
?_1964: mov edx, dword [ebx+10H]
    mov ecx, dword [eax+10H]
    mov edx, dword [esi+edx]
    mov dword [esi+ecx], edx
    mov ecx, dword [ebx+10H]
    mov edx, dword [eax+10H]
    mov ecx, dword [esi+ecx+4H]
    mov dword [esi+edx+4H], ecx
    mov edx, dword [ebx+10H]
    mov ecx, dword [eax+10H]
    mov dx, word [esi+edx+8H]
    mov word [esi+ecx+8H], dx
    mov ecx, dword [ebx+10H]
    mov edx, dword [eax+10H]
    mov cx, word [esi+ecx+0AH]
    mov word [esi+edx+0AH], cx
    mov edx, dword [ebx+10H]
    mov ecx, dword [eax+10H]
    mov dl, byte [esi+edx+0CH]
    mov byte [esi+ecx+0CH], dl
    add esi, 20
    dec edi
    jnz ?_1964
?_1965: mov cl, byte [ebx+18H]
    push ebx
    mov byte [eax+18H], cl
    mov dl, byte [ebx+19H]
    mov byte [eax+19H], dl
    mov cl, byte [ebx+1AH]
    mov byte [eax+1AH], cl
    mov dl, byte [ebx+1BH]
    mov byte [eax+1BH], dl
    call ?_1966
    mov eax, dword [esp+28H]
    add esp, 4
    mov eax, dword [eax+65H]
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 16
    ret
    nop
    nop
    nop
    nop
    nop
    nop
