; ---- 10001530 ----
?_0027:
    mov eax, dword [esp+4H]
    xor ecx, ecx
    cmp eax, ecx
    push esi
    jz ?_0029
    mov esi, dword [eax+1CH]
    cmp esi, ecx
    jz ?_0029
    cmp dword [eax+20H], ecx
    jz ?_0029
    cmp dword [eax+24H], ecx
    jz ?_0029
    mov dword [eax+14H], ecx
    mov dword [eax+8H], ecx
    mov dword [eax+18H], ecx
    mov dword [eax+2CH], 2
    mov edx, dword [esi+8H]
    mov dword [esi+14H], ecx
    mov dword [esi+10H], edx
    mov edx, dword [esi+18H]
    cmp edx, ecx
    jge ?_0028
    mov dword [esi+18H], ecx
?_0028: mov edx, dword [esi+18H]
    push esi
    neg edx
    sbb edx, edx
    and edx, 47H
    add edx, 42
    mov dword [esi+4H], edx
    mov dword [eax+30H], 1
    mov dword [esi+20H], ecx
    call ?_0712
    push esi
    call ?_0065
    add esp, 8
    xor eax, eax
    pop esi
    ret
