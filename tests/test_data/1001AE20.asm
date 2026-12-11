; ---- 1001AE20 ----
?_3188:
    mov ecx, dword [esp+0CH]
    push edi
    test ecx, ecx
    jz ?_3198
    push esi
    push ebx
    mov ebx, ecx
    mov esi, dword [esp+14H]
    test esi, 3H
    mov edi, dword [esp+10H]
    jnz ?_3189
    shr ecx, 2
    jnz ?_3200
    jmp ?_3191
?_3189: mov al, byte [esi]
    inc esi
    mov byte [edi], al
    inc edi
    dec ecx
    jz ?_3192
    test al, al
    jz ?_3193
    test esi, 3H
    jnz ?_3189
    mov ebx, ecx
    shr ecx, 2
    jnz ?_3200
?_3190: and ebx, 03H
    jz ?_3192
?_3191: mov al, byte [esi]
    inc esi
    mov byte [edi], al
    inc edi
    test al, al
    jz ?_3197
    dec ebx
    jnz ?_3191
?_3192: mov eax, dword [esp+10H]
    pop ebx
    pop esi
    pop edi
    ret
?_3193: test edi, 3H
    jz ?_3195
?_3194: mov byte [edi], al
    inc edi
    dec ecx
    je ?_3208
    test edi, 3H
    jnz ?_3194
?_3195: mov ebx, ecx
    shr ecx, 2
    jnz ?_3205
?_3196: mov byte [edi], al
    inc edi
?_3197: dec ebx
    jnz ?_3196
    pop ebx
    pop esi
?_3198: mov eax, dword [esp+8H]
    pop edi
    ret
?_3199: mov dword [edi], edx
    add edi, 4
    dec ecx
    jz ?_3190
?_3200: mov edx, 2130640639
    mov eax, dword [esi]
    add edx, eax
    xor eax, 0FFFFFFFFH
    xor eax, edx
    mov edx, dword [esi]
    add esi, 4
    test eax, 81010100H
    jz ?_3199
    test dl, dl
    jz ?_3203
    test dh, dh
    jz ?_3202
    test edx, 0FF0000H
    jz ?_3201
    test edx, 0FF000000H
    jnz ?_3199
    mov dword [edi], edx
    jmp ?_3204
?_3201: and edx, 0FFFFH
    mov dword [edi], edx
    jmp ?_3204
?_3202: and edx, 0FFH
    mov dword [edi], edx
    jmp ?_3204
?_3203: xor edx, edx
    mov dword [edi], edx
?_3204: add edi, 4
    xor eax, eax
    dec ecx
    jz ?_3207
?_3205: xor eax, eax
?_3206: mov dword [edi], eax
    add edi, 4
    dec ecx
    jnz ?_3206
?_3207: and ebx, 03H
    jnz ?_3196
?_3208: mov eax, dword [esp+10H]
    pop ebx
    pop esi
    pop edi
    ret
    int 3
    int 3
?_3209: lea eax, [edx-1H]
    pop ebx
    ret
ALIGN 16
