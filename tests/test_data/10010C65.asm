; ---- 10010C65 ----
?_1950:
    lea edx, [eax+140H]
    mov ebp, 16
    mov dword [esi+0CH], edx
    lea edx, [eax+1E0H]
    mov dword [esi+10H], edx
    lea edx, [eax+230H]
    mov dword [esi+14H], edx
    mov edx, 65535
?_1951: mov dword [eax], ebx
    mov dword [eax+10H], ecx
    mov dword [eax+4H], edi
    mov word [eax+8H], dx
    add ecx, 68
    add eax, 20
    dec ebp
    jnz ?_1951
    mov ebp, 8
?_1952: mov dword [eax], 1
    mov dword [eax+10H], ecx
    mov dword [eax+4H], edi
    mov word [eax+8H], dx
    add ecx, 136
    add eax, 20
    dec ebp
    jnz ?_1952
    mov ebp, 4
?_1953: mov dword [eax], 2
    mov dword [eax+10H], ecx
    mov dword [eax+4H], edi
    mov word [eax+8H], dx
    add ecx, 272
    add eax, 20
    dec ebp
    jnz ?_1953
    mov ebp, 2
?_1954: mov dword [eax], 3
    mov dword [eax+10H], ecx
    mov dword [eax+4H], edi
    mov word [eax+8H], dx
    add ecx, 544
    add eax, 20
    dec ebp
    jnz ?_1954
    mov eax, dword [esp+14H]
    pop edi
    mov dword [eax+65H], esi
    mov eax, esi
    pop esi
    pop ebp
    pop ebx
    ret
