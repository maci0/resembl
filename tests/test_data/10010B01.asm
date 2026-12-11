; ---- 10010B01 ----
?_1941:
    xor edx, edx
    mov dl, byte [ebp+247H]
    mov eax, dword [?_4928+edx*4]
    mov ecx, eax
    shl ecx, 4
    add ecx, eax
    xor eax, eax
    shl ecx, 2
    mov edx, ecx
    shr ecx, 2
    rep stosd
    mov ecx, edx
    and ecx, 03H
    rep stosb
    xor ecx, ecx
    xor eax, eax
    mov cl, byte [ebp+247H]
    or edi, 0FFFFFFFFH
    cmp dword [?_4928+ecx*4], ebx
    jle ?_1943
    xor ecx, ecx
?_1942: mov edx, dword [esi+20H]
    inc eax
    mov dword [ecx+edx], edi
    xor edx, edx
    mov dl, byte [ebp+247H]
    add ecx, 68
    cmp eax, dword [?_4928+edx*4]
    jl ?_1942
?_1943: mov edx, dword [esi+4H]
    mov eax, dword [esi+1CH]
    mov ecx, dword [esi+20H]
    cmp edx, 1
    mov dword [esi+8H], eax
    mov byte [esi+18H], 1
    mov byte [esi+19H], bl
    mov byte [esi+1AH], bl
    mov byte [esi+1BH], bl
    jnz ?_1946
    lea edx, [eax+0A0H]
    mov dword [esi+10H], ebx
    mov dword [esi+0CH], edx
    mov dword [esi+14H], ebx
    mov ebp, 8
    mov edx, 65535
?_1944: mov dword [eax], ebx
    mov dword [eax+10H], ecx
    mov dword [eax+4H], edi
    mov word [eax+8H], dx
    add ecx, 68
    add eax, 20
    dec ebp
    jnz ?_1944
    mov ebp, 4
?_1945: mov dword [eax], 1
    mov dword [eax+10H], ecx
    mov dword [eax+4H], edi
    mov word [eax+8H], dx
    add ecx, 136
    add eax, 20
    dec ebp
    jnz ?_1945
    mov eax, dword [esp+14H]
    pop edi
    mov dword [eax+65H], esi
    mov eax, esi
    pop esi
    pop ebp
    pop ebx
    ret
