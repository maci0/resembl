; ---- 1000AAC0 ----
?_1119:
    sub esp, 8
    push ebx
    push ebp
    mov ebp, ?_5765
    push esi
    push edi
    mov dword [esp+14H], ebp
?_1120: mov esi, dword [ebp]
    xor ebx, ebx
    test esi, esi
    je ?_1136
?_1121: mov ecx, dword [esi+95H]
    lea eax, [esi+95H]
    mov dword [esp+10H], ecx
    mov cl, byte [esi]
    test ebx, ebx
    mov edi, 1
    jnz ?_1123
    cmp cl, 5
    jnz ?_1125
    mov ebx, esi
?_1122: test ebx, ebx
    jz ?_1125
    jmp ?_1135
?_1123: cmp cl, 6
    jnz ?_1122
    push ebx
    call ?_1380
    add esp, 4
    test eax, eax
    jnz ?_1124
    xor edi, edi
?_1124: mov edx, dword [ebx+95H]
    lea eax, [ebx+95H]
    mov esi, ebx
    xor ebx, ebx
    test edi, edi
    mov dword [esp+10H], edx
    je ?_1135
?_1125: cmp esi, dword [ebp]
    jnz ?_1126
    mov ecx, dword [esp+10H]
    mov dword [ebp], ecx
    jmp ?_1127
?_1126: mov edx, dword [esi+91H]
    mov ecx, dword [eax]
    mov dword [edx+95H], ecx
    mov edx, dword [eax]
    mov ecx, dword [esi+91H]
    mov dword [edx+91H], ecx
?_1127: mov dword [esi+91H], 0
    mov edx, dword [ebp+8H]
    mov dword [eax], edx
    mov dword [ebp+8H], esi
    mov al, byte [esi]
    cmp al, 106
    jnc ?_1134
    cmp al, 32
    jnz ?_1128
    cmp byte [esi+10H], 14
    jnz ?_1128
    xor ecx, ecx
    mov cl, byte [esi+3H]
    mov eax, ecx
    shl eax, 4
    add eax, ecx
    shl eax, 8
    add eax, ecx
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*8]
    test byte [?_5761+eax*4], 40H
    jz ?_1128
    push 1
    push ?_5233
    push 1838
    push ?_5209
    call ?_0267
    add esp, 16
?_1128: xor ecx, ecx
    push 0
    mov cl, byte [esi]
    push esi
    call near [?_5258+ecx*4]
    add esp, 8
    test eax, eax
    jne ?_1133
    cmp byte [esi], 32
    jnz ?_1129
    cmp byte [esi+10H], 14
    jnz ?_1129
    xor ecx, ecx
    mov cl, byte [esi+3H]
    mov eax, ecx
    shl eax, 4
    add eax, ecx
    shl eax, 8
    add eax, ecx
    shl eax, 4
    add eax, ecx
    mov ecx, 38
    lea edx, [eax+eax*8]
    lea edi, [?_5764+edx*4]
    rep movsd
    movsb
    jmp ?_1135
?_1129: xor ecx, ecx
    mov cl, byte [esi+3H]
    mov eax, ecx
    shl eax, 4
    add eax, ecx
    shl eax, 8
    add eax, ecx
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*8]
    mov cl, byte [?_5761+eax*4]
    lea eax, [?_5761+eax*4]
    test cl, 01H
    jz ?_1130
    push esi
    push eax
    call ?_1110
    add esp, 8
    cmp eax, -1
    je ?_1137
?_1130: mov dword [esi+4H], -1
    xor ebp, ebp
    mov edi, ?_5761
?_1131: xor eax, eax
    mov al, byte [esi+3H]
    cmp ebp, eax
    jz ?_1132
    test byte [edi], 01H
    jz ?_1132
    push esi
    push edi
    call ?_1110
    add esp, 8
    cmp eax, -1
    je ?_1137
?_1132: add edi, 2507364
    inc ebp
    cmp edi, ?_5770
    jl ?_1131
    mov ebp, dword [esp+14H]
    jmp ?_1135
?_1133: xor ecx, ecx
    mov cl, byte [esi+3H]
    mov eax, ecx
    shl eax, 4
    add eax, ecx
    shl eax, 8
    add eax, ecx
    shl eax, 4
    add eax, ecx
    lea ecx, [eax+eax*8]
    test byte [?_5761+ecx*4], 01H
    jz ?_1135
    xor ecx, ecx
    push esi
    mov cl, byte [esi+3H]
    mov byte [esi], 2
    mov eax, ecx
    shl eax, 4
    add eax, ecx
    shl eax, 8
    add eax, ecx
    shl eax, 4
    add eax, ecx
    lea edx, [eax+eax*8]
    lea eax, [?_5761+edx*4]
    push eax
    call ?_1110
    add esp, 8
    cmp eax, -1
    jz ?_1137
    jmp ?_1135
?_1134: push 1
    push ?_5232
    push 1878
    push ?_5209
    call ?_0267
    add esp, 16
?_1135: mov esi, dword [esp+10H]
    test esi, esi
    jne ?_1121
?_1136: add ebp, 2507364
    cmp ebp, ?_5773
    mov dword [esp+14H], ebp
    jl ?_1120
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 8
    ret
