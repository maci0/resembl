; ---- 10022190 ----
?_4583:
    push ebp
    mov ebp, esp
    mov eax, 4100
    call ?_3168
    push ebx
    push esi
    xor esi, esi
    push 1
    push esi
    push dword [ebp+8H]
    call ?_3577
    or ebx, 0FFFFFFFFH
    add esp, 12
    cmp eax, ebx
    mov dword [ebp-4H], eax
    je ?_4591
    push 2
    push esi
    push dword [ebp+8H]
    call ?_3577
    add esp, 12
    cmp eax, ebx
    je ?_4591
    push edi
    mov edi, dword [ebp+0CH]
    sub edi, eax
    test edi, edi
    jle ?_4589
    mov ebx, 4096
    lea eax, [ebp-1004H]
    push ebx
    push esi
    push eax
    call ?_4392
    push 32768
    push dword [ebp+8H]
    call ?_4768
    add esp, 20
    mov dword [ebp+0CH], eax
?_4584: cmp edi, ebx
    mov eax, ebx
    jge ?_4585
    mov eax, edi
?_4585: push eax
    lea eax, [ebp-1004H]
    push eax
    push dword [ebp+8H]
    call ?_3890
    add esp, 12
    cmp eax, -1
    jz ?_4586
    sub edi, eax
    test edi, edi
    jle ?_4588
    jmp ?_4584
?_4586: call ?_3108
    cmp dword [eax], 5
    jnz ?_4587
    call ?_3107
    mov dword [eax], 13
?_4587: or esi, 0FFFFFFFFH
?_4588: push dword [ebp+0CH]
    push dword [ebp+8H]
    call ?_4768
    pop ecx
    pop ecx
    jmp ?_4590
?_4589: jge ?_4590
    push 0
    push dword [ebp+0CH]
    push dword [ebp+8H]
    call ?_3577
    push dword [ebp+8H]
    call ?_4218
    add esp, 16
    push eax
    call near [imp_SetEndOfFile]
    mov esi, eax
    neg esi
    sbb esi, esi
    neg esi
    dec esi
    cmp esi, ebx
    jnz ?_4590
    call ?_3107
    mov dword [eax], 13
    call near [imp_GetLastError]
    mov edi, eax
    call ?_3108
    mov dword [eax], edi
?_4590: push 0
    push dword [ebp-4H]
    push dword [ebp+8H]
    call ?_3577
    add esp, 12
    mov eax, esi
    pop edi
    jmp ?_4592
?_4591: mov eax, ebx
?_4592: pop esi
    pop ebx
    leave
    ret
