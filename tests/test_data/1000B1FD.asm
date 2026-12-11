; ---- 1000B1FD ----
?_1164:
    cmp ecx, 30
    jge ?_1163
    lea eax, [ecx+ecx*2]
    shl eax, 3
    cmp dword [?_5701+eax], -1
    jnz ?_1163
    cmp byte [?_5704+eax], 3
    jnz ?_1163
    cmp dword [?_5703+eax], 4
    jge ?_1163
    mov bl, byte [?_5702+eax]
    mov al, byte [esi+6H]
    cmp al, bl
    jnz ?_1163
    mov dl, byte [esi+5H]
    cmp dl, -1
    jz ?_1167
    xor ecx, ecx
    mov eax, ?_5700
?_1165: cmp byte [eax], dl
    jz ?_1166
    add eax, 24
    inc ecx
    cmp eax, ?_5735
    jl ?_1165
    pop esi
    xor eax, eax
    pop ebx
    ret
?_1166: cmp ecx, 30
    jge ?_1163
    lea eax, [ecx+ecx*2]
    shl eax, 3
    cmp bl, byte [?_5702+eax]
    jnz ?_1163
    cmp dword [?_5701+eax], -1
    jnz ?_1163
    cmp byte [?_5704+eax], 3
    jnz ?_1163
    cmp dword [?_5703+eax], 4
    jge ?_1163
?_1167: pop esi
    mov eax, 1
    pop ebx
    ret
    nop
    nop
    nop
?_1168: sub esp, 24
    push ebx
    push ebp
    push esi
    mov esi, dword [esp+28H]
    push edi
    mov eax, dword [esi]
    push eax
    call ?_2817
    mov ebp, eax
    add esp, 4
    test ebp, ebp
    jz ?_1170
    cmp word [ebp], -1
    jz ?_1170
    mov al, byte [ebp+168H]
    test al, al
    jnz ?_1170
    mov al, byte [esi+4H]
    xor edx, edx
    mov ecx, ?_5700
?_1169: cmp byte [ecx], al
    jz ?_1171
    add ecx, 24
    inc edx
    cmp ecx, ?_5735
    jl ?_1169
?_1170: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 24
    ret
