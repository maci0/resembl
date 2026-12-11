; ---- 1001AF30 ----
?_3210:
    xor eax, eax
    mov al, byte [esp+8H]
?_3211: push ebx
    mov ebx, eax
    shl eax, 8
    mov edx, dword [esp+8H]
    test edx, 3H
    jz ?_3213
?_3212: mov cl, byte [edx]
    inc edx
    cmp cl, bl
    jz ?_3209
    test cl, cl
    jz ?_3216
    test edx, 3H
    jnz ?_3212
?_3213: or ebx, eax
    push edi
    mov eax, ebx
    shl ebx, 16
    push esi
    or ebx, eax
?_3214: mov ecx, dword [edx]
    mov edi, 2130640639
    mov eax, ecx
    mov esi, edi
    xor ecx, ebx
    add esi, eax
    add edi, ecx
    xor ecx, 0FFFFFFFFH
    xor eax, 0FFFFFFFFH
    xor ecx, edi
    xor eax, esi
    add edx, 4
    and ecx, 81010100H
    jnz ?_3217
    and eax, 81010100H
    jz ?_3214
    and eax, 1010100H
    jnz ?_3215
    and esi, 80000000H
    jnz ?_3214
?_3215: pop esi
    pop edi
?_3216: pop ebx
    xor eax, eax
    ret
