; ---- 1001AA99 ----
?_3144:
    push ebp
    mov ebp, esp
    push ecx
    push ebx
    push esi
    push edi
    mov edi, dword [ebp+0CH]
    imul edi, dword [ebp+10H]
    mov ebx, dword [ebp+8H]
    mov ecx, edi
    test edi, edi
    mov dword [ebp-4H], edi
    mov dword [ebp+8H], ecx
    jnz ?_3145
    xor eax, eax
    jmp ?_3154
?_3145: mov esi, dword [ebp+14H]
    test word [esi+0CH], 10CH
    jz ?_3146
    mov eax, dword [esi+18H]
    mov dword [ebp+14H], eax
    jmp ?_3148
?_3146: mov dword [ebp+14H], 4096
    jmp ?_3148
?_3147: mov ecx, dword [ebp+8H]
?_3148:
    test word [esi+0CH], 10CH
    jz ?_3150
    mov eax, dword [esi+4H]
    test eax, eax
    jz ?_3150
    cmp ecx, eax
    mov edi, ecx
    jc ?_3149
    mov edi, eax
?_3149: push edi
    push dword [esi]
    push ebx
    call ?_3909
    sub dword [ebp+8H], edi
    sub dword [esi+4H], edi
    add dword [esi], edi
    add esp, 12
    add ebx, edi
    mov edi, dword [ebp-4H]
    jmp ?_3153
?_3150: cmp ecx, dword [ebp+14H]
    jc ?_3152
    cmp dword [ebp+14H], 0
    mov eax, ecx
    jz ?_3151
    xor edx, edx
    div dword [ebp+14H]
    mov eax, ecx
    sub eax, edx
?_3151: push eax
    push ebx
    push dword [esi+10H]
    call ?_3964
    add esp, 12
    test eax, eax
    jz ?_3155
    cmp eax, -1
    jz ?_3156
    sub dword [ebp+8H], eax
    add ebx, eax
    jmp ?_3153
?_3152: push esi
    call ?_3954
    cmp eax, -1
    pop ecx
    jz ?_3157
    mov byte [ebx], al
    mov eax, dword [esi+18H]
    inc ebx
    dec dword [ebp+8H]
    mov dword [ebp+14H], eax
?_3153: cmp dword [ebp+8H], 0
    jne ?_3147
    mov eax, dword [ebp+10H]
?_3154: pop edi
    pop esi
    pop ebx
    leave
    ret
?_3155: or dword [esi+0CH], 10H
    jmp ?_3157
?_3156: or dword [esi+0CH], 20H
?_3157: mov eax, edi
    xor edx, edx
    sub eax, dword [ebp+8H]
    div dword [ebp+0CH]
    jmp ?_3154
