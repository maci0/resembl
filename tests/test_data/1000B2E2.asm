; ---- 1000B2E2 ----
?_1171:
    cmp edx, 30
    jge ?_1170
    mov cl, byte [esi+6H]
    lea edx, [edx+edx*2]
    shl edx, 3
    mov byte [esp+2CH], cl
    mov al, byte [?_5702+edx]
    cmp cl, al
    jnz ?_1170
    mov bl, byte [esi+5H]
    cmp bl, -1
    je ?_1174
    xor esi, esi
    mov ecx, ?_5700
?_1172: cmp byte [ecx], bl
    jz ?_1173
    add ecx, 24
    inc esi
    cmp ecx, ?_5735
    jl ?_1172
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 24
    ret
?_1173: cmp esi, 30
    jge ?_1170
    lea ebx, [esi+esi*2]
    shl ebx, 3
    cmp al, byte [?_5702+ebx]
    jnz ?_1170
    and eax, 0FFH
    lea edi, [esp+10H]
    lea ecx, [eax+eax*2]
    mov eax, dword [esp+2CH]
    lea esi, [?_5234+ecx*8]
    mov ecx, 6
    rep movsd
    mov esi, dword [esp+10H]
    mov ecx, eax
    and ecx, 0FFH
    cmp esi, ecx
    jne ?_1170
    mov ecx, dword [esp+20H]
    test ecx, ecx
    je ?_1170
    mov ecx, dword [?_5701+edx]
    or esi, 0FFFFFFFFH
    cmp ecx, esi
    jne ?_1170
    cmp byte [?_5704+edx], 3
    jne ?_1170
    mov edi, dword [?_5703+edx]
    mov ecx, 4
    cmp edi, ecx
    jge ?_1170
    cmp dword [?_5701+ebx], esi
    jne ?_1170
    cmp dword [?_5703+ebx], ecx
    jge ?_1170
    mov byte [ebp+168H], al
    mov ecx, dword [?_5703+edx]
    inc ecx
    pop edi
    mov dword [?_5703+edx], ecx
    mov eax, dword [?_5703+ebx]
    inc eax
    pop esi
    mov dword [?_5703+ebx], eax
    pop ebp
    mov eax, 1
    pop ebx
    add esp, 24
    ret
