; ---- 10021732 ----
?_4464:
    push ebp
    mov ebp, esp
    sub esp, 24
    mov eax, dword [ebp+8H]
    push ebx
    push esi
    push edi
    movzx ecx, word [eax+0AH]
    mov ebx, ecx
    and ecx, 8000H
    mov dword [ebp+8H], ecx
    mov ecx, dword [eax+6H]
    mov dword [ebp-0CH], ecx
    mov ecx, dword [eax+2H]
    movzx eax, word [eax]
    mov edi, dword [ebp+10H]
    and ebx, 7FFFH
    sub ebx, 16383
    mov dword [ebp-8H], ecx
    shl eax, 16
    cmp ebx, -16383
    mov dword [ebp-4H], eax
    jnz ?_4467
    lea eax, [ebp-0CH]
    xor esi, esi
    push eax
    call ?_4456
    test eax, eax
    pop ecx
    jne ?_4473
    lea eax, [ebp-0CH]
    push eax
    call ?_4455
    pop ecx
?_4465: push 2
?_4466: pop eax
    jmp ?_4474
?_4467: lea eax, [ebp-0CH]
    push eax
    lea eax, [ebp-18H]
    push eax
    call ?_4453
    push dword [edi+8H]
    lea eax, [ebp-0CH]
    push eax
    call ?_4449
    add esp, 16
    test eax, eax
    jz ?_4468
    inc ebx
?_4468: mov eax, dword [edi+4H]
    mov ecx, eax
    sub ecx, dword [edi+8H]
    cmp ebx, ecx
    jge ?_4469
    lea eax, [ebp-0CH]
    push eax
    call ?_4455
    pop ecx
    jmp ?_4470
?_4469: cmp ebx, eax
    jg ?_4471
    sub eax, ebx
    mov esi, eax
    lea eax, [ebp-18H]
    push eax
    lea eax, [ebp-0CH]
    push eax
    call ?_4453
    lea eax, [ebp-0CH]
    push esi
    push eax
    call ?_4459
    push dword [edi+8H]
    lea eax, [ebp-0CH]
    push eax
    call ?_4449
    mov eax, dword [edi+0CH]
    inc eax
    push eax
    lea eax, [ebp-0CH]
    push eax
    call ?_4459
    add esp, 32
?_4470: xor esi, esi
    jmp ?_4465
?_4471: cmp ebx, dword [edi]
    jl ?_4472
    lea eax, [ebp-0CH]
    push eax
    call ?_4455
    push dword [edi+0CH]
    or byte [ebp-9H], 0FFFFFF80H
    lea eax, [ebp-0CH]
    push eax
    call ?_4459
    mov esi, dword [edi+14H]
    add esp, 12
    add esi, dword [edi]
    push 1
    jmp ?_4466
?_4472: push dword [edi+0CH]
    mov esi, dword [edi+14H]
    and byte [ebp-9H], 7FH
    lea eax, [ebp-0CH]
    push eax
    add esi, ebx
    call ?_4459
    pop ecx
    pop ecx
?_4473: xor eax, eax
?_4474: push 31
    pop ecx
    sub ecx, dword [edi+0CH]
    mov edi, dword [edi+10H]
    shl esi, cl
    mov ecx, dword [ebp+8H]
    neg ecx
    sbb ecx, ecx
    and ecx, 80000000H
    or esi, ecx
    or esi, dword [ebp-0CH]
    cmp edi, 64
    jnz ?_4475
    mov ecx, dword [ebp+0CH]
    mov edx, dword [ebp-8H]
    mov dword [ecx+4H], esi
    mov dword [ecx], edx
    jmp ?_4476
?_4475: cmp edi, 32
    jnz ?_4476
    mov ecx, dword [ebp+0CH]
    mov dword [ecx], esi
?_4476: pop edi
    pop esi
    pop ebx
    leave
    ret
