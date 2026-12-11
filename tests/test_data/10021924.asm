; ---- 10021924 ----
?_4481:
    push ebp
    mov ebp, esp
    mov edx, dword [ebp+10H]
    push ebx
    mov ebx, dword [ebp+0CH]
    push esi
    mov esi, dword [ebp+8H]
    mov ecx, dword [edx+0CH]
    push edi
    lea edi, [esi+1H]
    mov byte [esi], 48
    test ebx, ebx
    mov eax, edi
    jle ?_4485
    mov dword [ebp+8H], ebx
    xor ebx, ebx
?_4482: mov dl, byte [ecx]
    test dl, dl
    jz ?_4483
    movsx edx, dl
    inc ecx
    jmp ?_4484
?_4483: push 48
    pop edx
?_4484: mov byte [eax], dl
    inc eax
    dec dword [ebp+8H]
    jnz ?_4482
    mov edx, dword [ebp+10H]
?_4485: and byte [eax], 00H
    test ebx, ebx
    jl ?_4488
    cmp byte [ecx], 53
    jl ?_4488
?_4486: dec eax
    cmp byte [eax], 57
    jnz ?_4487
    mov byte [eax], 48
    jmp ?_4486
?_4487: inc byte [eax]
?_4488: cmp byte [esi], 49
    jnz ?_4489
    inc dword [edx+4H]
    jmp ?_4490
?_4489: push edi
    call ?_3393
    inc eax
    push eax
    push edi
    push esi
    call ?_3251
    add esp, 16
?_4490: pop edi
    pop esi
    pop ebx
    pop ebp
    ret
