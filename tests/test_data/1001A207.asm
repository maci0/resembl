; ---- 1001A207 ----
?_3035:
    push ebp
    mov ebp, esp
    push ebx
    push esi
    push edi
    push dword [ebp+8H]
    call ?_3393
    mov esi, dword [ebp+0CH]
    mov edi, eax
    push esi
    call ?_3366
    push esi
    call ?_3385
    push esi
    push edi
    push 1
    mov ebx, eax
    push dword [ebp+8H]
    call ?_3127
    push esi
    push ebx
    mov dword [ebp+8H], eax
    call ?_3391
    push esi
    call ?_3370
    add esp, 40
    xor eax, eax
    cmp dword [ebp+8H], edi
    pop edi
    pop esi
    sete al
    dec eax
    pop ebx
    pop ebp
    ret
