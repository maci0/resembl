; ---- 1002255E ----
?_4626:
    push ebp
    mov ebp, esp
    sub esp, 92
    push ebx
    push esi
    push edi
    mov edi, dword [ebp+10H]
    lea eax, [ebp-5CH]
    push 1
    mov dword [ebp-0CH], eax
    xor eax, eax
    pop edx
    mov dword [ebp-28H], eax
    mov dword [ebp-18H], edx
    mov dword [ebp-4H], eax
    mov dword [ebp-10H], eax
    mov dword [ebp-24H], eax
    mov dword [ebp-20H], eax
    mov dword [ebp-2CH], eax
    mov dword [ebp-30H], eax
    mov dword [ebp-1CH], eax
    mov dword [ebp-8H], eax
    mov dword [ebp-14H], eax
    mov dword [ebp+10H], edi
?_4627: mov cl, byte [edi]
    cmp cl, 32
    jz ?_4628
    cmp cl, 9
    jz ?_4628
    cmp cl, 10
    jz ?_4628
    cmp cl, 13
    jnz ?_4629
?_4628: inc edi
    jmp ?_4627
