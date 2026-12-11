; ---- 10010BD8 ----
?_1946:
    cmp edx, 2
    jne ?_1950
    lea edx, [eax+0F0H]
    mov dword [esi+14H], ebx
    mov dword [esi+0CH], edx
    lea edx, [eax+168H]
    mov dword [esi+10H], edx
    mov ebp, 12
    mov edx, 65535
?_1947: mov dword [eax], ebx
    mov dword [eax+10H], ecx
    mov dword [eax+4H], edi
    mov word [eax+8H], dx
    add ecx, 68
    add eax, 20
    dec ebp
    jnz ?_1947
    mov ebp, 6
?_1948: mov dword [eax], 1
    mov dword [eax+10H], ecx
    mov dword [eax+4H], edi
    mov word [eax+8H], dx
    add ecx, 136
    add eax, 20
    dec ebp
    jnz ?_1948
    mov ebp, 2
?_1949: mov dword [eax], 2
    mov dword [eax+10H], ecx
    mov dword [eax+4H], edi
    mov word [eax+8H], dx
    add ecx, 272
    add eax, 20
    dec ebp
    jnz ?_1949
    mov eax, dword [esp+14H]
    pop edi
    mov dword [eax+65H], esi
    mov eax, esi
    pop esi
    pop ebp
    pop ebx
    ret
