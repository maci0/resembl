; ---- 1001B8FB ----
?_3333:
    mov eax, dword [esp+8H]
    cmp eax, 1
    jne ?_3336
    call near [imp_GetVersion]
    push 1
    mov dword [?_5558], eax
    call ?_3655
    test eax, eax
    pop ecx
    jz ?_3334
    mov eax, dword [?_5558]
    xor ecx, ecx
    mov cl, byte [?_5559]
    and eax, 0FFH
    shr dword [?_5558], 16
    mov dword [?_5561], eax
    mov dword [?_5562], ecx
    shl eax, 8
    add eax, ecx
    mov dword [?_5560], eax
    call ?_3616
    test eax, eax
    jnz ?_3335
    call ?_3660
?_3334: xor eax, eax
    jmp ?_3340
?_3335: call near [imp_GetCommandLineA]
    mov dword [?_5815], eax
    call ?_4142
    mov dword [?_5574], eax
    call ?_3548
    call ?_4100
    call ?_4090
    call ?_3083
    inc dword [?_5573]
    jmp ?_3339
?_3336: xor ecx, ecx
    cmp eax, ecx
    jnz ?_3338
    cmp dword [?_5573], ecx
    jle ?_3334
    dec dword [?_5573]
    cmp dword [?_5570], ecx
    jnz ?_3337
    call ?_3087
?_3337: call ?_3569
    call ?_3618
    call ?_3660
    jmp ?_3339
?_3338: cmp eax, 3
    jnz ?_3339
    push ecx
    call ?_3624
    pop ecx
?_3339: push 1
    pop eax
?_3340: ret 12
entry@12:
    push ebp
    mov ebp, esp
    push ebx
    mov ebx, dword [ebp+8H]
    push esi
    mov esi, dword [ebp+0CH]
    push edi
    mov edi, dword [ebp+10H]
    test esi, esi
    jnz ?_3341
    cmp dword [?_5573], 0
    jmp ?_3344
?_3341: cmp esi, 1
    jz ?_3342
    cmp esi, 2
    jnz ?_3346
?_3342: mov eax, dword [?_5816]
    test eax, eax
    jz ?_3343
    push edi
    push esi
    push ebx
    call eax
    test eax, eax
    jz ?_3345
?_3343: push edi
    push esi
    push ebx
    call ?_3333
    test eax, eax
?_3344: jnz ?_3346
?_3345: xor eax, eax
    jmp ?_3351
?_3346: push edi
    push esi
    push ebx
    call ?_0952
    cmp esi, 1
    mov dword [ebp+0CH], eax
    jnz ?_3347
    test eax, eax
    jnz ?_3350
    push edi
    push eax
    push ebx
    call ?_3333
?_3347: test esi, esi
    jz ?_3348
    cmp esi, 3
    jnz ?_3350
?_3348: push edi
    push esi
    push ebx
    call ?_3333
    test eax, eax
    jnz ?_3349
    and dword [ebp+0CH], eax
?_3349: cmp dword [ebp+0CH], 0
    jz ?_3350
    mov eax, dword [?_5816]
    test eax, eax
    jz ?_3350
    push edi
    push esi
    push ebx
    call eax
    mov dword [ebp+0CH], eax
?_3350: mov eax, dword [ebp+0CH]
?_3351: pop edi
    pop esi
    pop ebx
    pop ebp
    ret 12
