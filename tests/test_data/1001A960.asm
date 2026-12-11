; ---- 1001A960 ----
?_3127:
    push ebp
    mov ebp, esp
    push ecx
    push ebx
    push esi
    push edi
    mov edi, dword [ebp+0CH]
    imul edi, dword [ebp+10H]
    mov eax, dword [ebp+8H]
    mov dword [ebp-4H], edi
    test edi, edi
    mov dword [ebp+8H], eax
    mov ebx, edi
    jnz ?_3128
    xor eax, eax
    jmp ?_3139
?_3128: mov esi, dword [ebp+14H]
    test word [esi+0CH], 10CH
    jz ?_3129
    mov eax, dword [esi+18H]
    mov dword [ebp+14H], eax
    jmp ?_3130
?_3129: mov dword [ebp+14H], 4096
?_3130: mov ecx, dword [esi+0CH]
    and ecx, 108H
    jz ?_3132
    mov eax, dword [esi+4H]
    test eax, eax
    jz ?_3132
    cmp ebx, eax
    mov edi, ebx
    jc ?_3131
    mov edi, eax
?_3131: push edi
    push dword [ebp+8H]
    push dword [esi]
    call ?_3909
    sub dword [esi+4H], edi
    add dword [esi], edi
    add esp, 12
    sub ebx, edi
    add dword [ebp+8H], edi
    jmp ?_3136
?_3132: cmp ebx, dword [ebp+14H]
    jc ?_3137
    test ecx, ecx
    jz ?_3133
    push esi
    call ?_3174
    test eax, eax
    pop ecx
    jnz ?_3141
?_3133: cmp dword [ebp+14H], 0
    jz ?_3134
    mov eax, ebx
    xor edx, edx
    div dword [ebp+14H]
    mov edi, ebx
    sub edi, edx
    jmp ?_3135
?_3134: mov edi, ebx
?_3135: push edi
    push dword [ebp+8H]
    push dword [esi+10H]
    call ?_3888
    add esp, 12
    cmp eax, -1
    jz ?_3140
    add dword [ebp+8H], eax
    sub ebx, eax
    cmp eax, edi
    jc ?_3140
?_3136: mov edi, dword [ebp-4H]
    jmp ?_3138
?_3137: mov eax, dword [ebp+8H]
    push esi
    movsx eax, byte [eax]
    push eax
    call ?_3427
    pop ecx
    cmp eax, -1
    pop ecx
    jz ?_3141
    inc dword [ebp+8H]
    mov eax, dword [esi+18H]
    dec ebx
    mov dword [ebp+14H], eax
    test eax, eax
    jg ?_3138
    mov dword [ebp+14H], 1
?_3138: test ebx, ebx
    jne ?_3130
    mov eax, dword [ebp+10H]
?_3139: pop edi
    pop esi
    pop ebx
    leave
    ret
?_3140: or dword [esi+0CH], 20H
    mov eax, dword [ebp-4H]
    jmp ?_3142
?_3141: mov eax, edi
?_3142: sub eax, ebx
    xor edx, edx
    div dword [ebp+0CH]
    jmp ?_3139
