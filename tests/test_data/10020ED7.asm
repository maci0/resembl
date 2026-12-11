; ---- 10020ED7 ----
?_4343:
    mov eax, dword [esp+4H]
    push ebx
    push esi
    push edi
    mov esi, dword [eax]
    xor ebx, ebx
    call ?_3621
    test esi, esi
    mov edi, eax
    jge ?_4344
    xor eax, eax
    jmp ?_4352
?_4344: cmp dword [edi+40H], 0
    jnz ?_4345
    push 36
    call ?_3109
    pop ecx
    mov dword [edi+40H], eax
    test eax, eax
    mov ecx, ?_5619
    jz ?_4346
?_4345: mov ecx, dword [edi+40H]
?_4346: mov eax, esi
    mov edi, 126230400
    cdq
    idiv edi
    mov edx, eax
    imul edx, edx, -126230400
    add esi, edx
    lea edx, [eax*4+46H]
    mov eax, 31536000
    cmp esi, eax
    jl ?_4348
    sub esi, eax
    inc edx
    cmp esi, eax
    jl ?_4348
    sub esi, eax
    mov eax, 31622400
    inc edx
    cmp esi, eax
    jl ?_4347
    inc edx
    sub esi, eax
    jmp ?_4348
?_4347: push 1
    pop ebx
?_4348: mov eax, esi
    mov dword [ecx+14H], edx
    cdq
    mov edi, 86400
    idiv edi
    mov edi, ?_5494
    mov dword [ecx+1CH], eax
    imul eax, eax, -86400
    add esi, eax
    test ebx, ebx
    jnz ?_4349
    mov edi, ?_5496
?_4349: mov edx, dword [ecx+1CH]
    push 1
    pop eax
    lea ebx, [edi+4H]
?_4350: cmp dword [ebx], edx
    jge ?_4351
    inc eax
    add ebx, 4
    jmp ?_4350
?_4351: mov edx, dword [ecx+1CH]
    dec eax
    mov dword [ecx+10H], eax
    push 7
    sub edx, dword [edi+eax*4]
    mov eax, dword [esp+14H]
    mov edi, 86400
    mov dword [ecx+0CH], edx
    mov eax, dword [eax]
    cdq
    idiv edi
    pop edi
    push 60
    add eax, 4
    cdq
    idiv edi
    mov eax, esi
    mov edi, 3600
    mov dword [ecx+18H], edx
    cdq
    idiv edi
    pop edi
    mov dword [ecx+8H], eax
    imul eax, eax, -3600
    add esi, eax
    mov eax, esi
    cdq
    idiv edi
    mov dword [ecx+4H], eax
    imul eax, eax, 60
    sub esi, eax
    and dword [ecx+20H], 00H
    mov dword [ecx], esi
    mov eax, ecx
?_4352: pop edi
    pop esi
    pop ebx
    ret
