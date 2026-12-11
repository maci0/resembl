; ---- 1001B5CC ----
?_3300:
    push ebp
    mov ebp, esp
    push -1
    push ?_4955
    push ?_3881
    mov eax, dword [fs:0H]
    push eax
    mov dword [fs:0H], esp
    sub esp, 40
    push ebx
    push esi
    push edi
    mov ebx, dword [ebp+8H]
    xor edi, edi
    cmp ebx, edi
    jnz ?_3301
    push dword [ebp+0CH]
    call ?_3109
    pop ecx
    jmp ?_3332
?_3301: mov esi, dword [ebp+0CH]
    cmp esi, edi
    jnz ?_3302
    push ebx
    call ?_3158
    pop ecx
    jmp ?_3331
?_3302: mov eax, dword [?_5808]
    cmp eax, 3
    jne ?_3314
?_3303: mov dword [ebp-24H], edi
    cmp esi, -32
    ja ?_3311
    push 9
    call ?_3610
    pop ecx
    mov dword [ebp-4H], edi
    push ebx
    call ?_3669
    pop ecx
    mov dword [ebp-28H], eax
    cmp eax, edi
    je ?_3309
    cmp esi, dword [?_5806]
    ja ?_3306
    push esi
    push ebx
    push eax
    call ?_3747
    add esp, 12
    test eax, eax
    jz ?_3304
    mov dword [ebp-24H], ebx
    jmp ?_3306
?_3304: push esi
    call ?_3697
    pop ecx
    mov dword [ebp-24H], eax
    cmp eax, edi
    jz ?_3306
    mov eax, dword [ebx-4H]
    dec eax
    mov dword [ebp-20H], eax
    cmp eax, esi
    jc ?_3305
    mov eax, esi
?_3305: push eax
    push ebx
    push dword [ebp-24H]
    call ?_3909
    push ebx
    call ?_3669
    mov dword [ebp-28H], eax
    push ebx
    push eax
    call ?_3673
    add esp, 24
?_3306: cmp dword [ebp-24H], edi
    jnz ?_3309
    cmp esi, edi
    jnz ?_3307
    push 1
    pop esi
    mov dword [ebp+0CH], esi
?_3307: add esi, 15
    and esi, 0FFFFFFF0H
    mov dword [ebp+0CH], esi
    push esi
    push edi
    push dword [?_5807]
    call near [imp_HeapAlloc]
    mov dword [ebp-24H], eax
    cmp eax, edi
    jz ?_3309
    mov eax, dword [ebx-4H]
    dec eax
    mov dword [ebp-20H], eax
    cmp eax, esi
    jc ?_3308
    mov eax, esi
?_3308: push eax
    push ebx
    push dword [ebp-24H]
    call ?_3909
    push ebx
    push dword [ebp-28H]
    call ?_3673
    add esp, 20
?_3309: or dword [ebp-4H], 0FFFFFFFFH
    call ?_3313
    cmp dword [ebp-28H], edi
    jnz ?_3311
    cmp esi, edi
    jnz ?_3310
    push 1
    pop esi
?_3310: add esi, 15
    and esi, 0FFFFFFF0H
    mov dword [ebp+0CH], esi
    push esi
    push ebx
    push edi
    push dword [?_5807]
    call near [imp_HeapReAlloc]
    mov dword [ebp-24H], eax
?_3311: mov eax, dword [ebp-24H]
    cmp eax, edi
    jne ?_3332
    cmp dword [?_5585], edi
    je ?_3332
    push esi
    call ?_3635
    pop ecx
    test eax, eax
    jne ?_3303
    jmp ?_3331
?_3312: mov esi, dword [ebp+0CH]
    mov ebx, dword [ebp+8H]
    xor edi, edi
?_3313: push 9
    call ?_3615
    pop ecx
    ret
?_3314: cmp eax, 2
    jne ?_3328
    cmp esi, -32
    ja ?_3317
    cmp esi, edi
    jbe ?_3315
    add esi, 15
    and esi, 0FFFFFFF0H
    jmp ?_3316
?_3315: push 16
    pop esi
?_3316: mov dword [ebp+0CH], esi
?_3317: mov dword [ebp-24H], edi
    cmp esi, -32
    ja ?_3325
    push 9
    call ?_3610
    pop ecx
    mov dword [ebp-4H], 1
    lea eax, [ebp-2CH]
    push eax
    lea eax, [ebp-38H]
    push eax
    push ebx
    call ?_3801
    add esp, 12
    mov edi, eax
    mov dword [ebp-30H], edi
    test edi, edi
    je ?_3323
    cmp esi, dword [?_5467]
    jnc ?_3321
    mov ebx, esi
    shr ebx, 4
    push ebx
    push edi
    push dword [ebp-2CH]
    push dword [ebp-38H]
    call ?_3859
    add esp, 16
    test eax, eax
    jz ?_3318
    mov eax, dword [ebp+8H]
    mov dword [ebp-24H], eax
    jmp ?_3320
?_3318: push ebx
    call ?_3808
    pop ecx
    mov dword [ebp-24H], eax
    test eax, eax
    jz ?_3320
    movzx eax, byte [edi]
    shl eax, 4
    mov dword [ebp-34H], eax
    cmp eax, esi
    jc ?_3319
    mov eax, esi
?_3319: push eax
    push dword [ebp+8H]
    push dword [ebp-24H]
    call ?_3909
    push edi
    push dword [ebp-2CH]
    push dword [ebp-38H]
    call ?_3806
    add esp, 24
?_3320: mov ebx, dword [ebp+8H]
?_3321: cmp dword [ebp-24H], 0
    jnz ?_3324
    push esi
    push 0
    push dword [?_5807]
    call near [imp_HeapAlloc]
    mov dword [ebp-24H], eax
    test eax, eax
    jz ?_3324
    movzx eax, byte [edi]
    shl eax, 4
    mov dword [ebp-34H], eax
    cmp eax, esi
    jc ?_3322
    mov eax, esi
?_3322: push eax
    push ebx
    push dword [ebp-24H]
    call ?_3909
    push edi
    push dword [ebp-2CH]
    push dword [ebp-38H]
    call ?_3806
    add esp, 24
    jmp ?_3324
?_3323: push esi
    push ebx
    push 0
    push dword [?_5807]
    call near [imp_HeapReAlloc]
    mov dword [ebp-24H], eax
?_3324: or dword [ebp-4H], 0FFFFFFFFH
    call ?_3327
?_3325: mov eax, dword [ebp-24H]
    cmp eax, edi
    jnz ?_3332
    cmp dword [?_5585], edi
    jz ?_3332
    push esi
    call ?_3635
    pop ecx
    test eax, eax
    jne ?_3317
    jmp ?_3331
?_3326: mov esi, dword [ebp+0CH]
    mov ebx, dword [ebp+8H]
?_3327: push 9
    call ?_3615
    pop ecx
    xor edi, edi
    ret
?_3328: xor eax, eax
    cmp esi, -32
    ja ?_3330
    cmp esi, edi
    jnz ?_3329
    push 1
    pop esi
?_3329: add esi, 15
    and esi, 0FFFFFFF0H
    push esi
    push ebx
    push edi
    push dword [?_5807]
    call near [imp_HeapReAlloc]
?_3330: cmp eax, edi
    jnz ?_3332
    cmp dword [?_5585], edi
    jz ?_3332
    push esi
    call ?_3635
    pop ecx
    test eax, eax
    jnz ?_3328
?_3331: xor eax, eax
?_3332: mov ecx, dword [ebp-10H]
    mov dword [fs:0H], ecx
    pop edi
    pop esi
    pop ebx
    leave
    ret
