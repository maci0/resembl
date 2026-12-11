; ---- 100216A5 ----
?_4459:
    push ebp
    mov ebp, esp
    sub esp, 12
    mov eax, dword [ebp+0CH]
    push ebx
    push esi
    push edi
    push 32
    mov edi, dword [ebp+8H]
    pop ebx
    or esi, 0FFFFFFFFH
    cdq
    mov ecx, ebx
    mov dword [ebp-4H], 3
    idiv ecx
    mov dword [ebp-0CH], eax
    mov eax, dword [ebp+0CH]
    cdq
    idiv ecx
    and dword [ebp+0CH], 00H
    mov ecx, edx
    shl esi, cl
    sub ebx, edx
    not esi
?_4460: mov eax, dword [edi]
    mov ecx, eax
    and ecx, esi
    mov dword [ebp-8H], ecx
    mov ecx, edx
    shr eax, cl
    or eax, dword [ebp+0CH]
    mov dword [edi], eax
    mov eax, dword [ebp-8H]
    mov ecx, ebx
    add edi, 4
    shl eax, cl
    dec dword [ebp-4H]
    mov dword [ebp+0CH], eax
    jnz ?_4460
    mov edi, dword [ebp-0CH]
    push 2
    pop ebx
    mov esi, edi
    push 8
    pop ecx
    shl esi, 2
?_4461: cmp ebx, edi
    jl ?_4462
    mov edx, dword [ebp+8H]
    mov eax, ecx
    sub eax, esi
    mov eax, dword [eax+edx]
    mov dword [ecx+edx], eax
    jmp ?_4463
?_4462: mov eax, dword [ebp+8H]
    and dword [ecx+eax], 00H
?_4463: dec ebx
    sub ecx, 4
    jns ?_4461
    pop edi
    pop esi
    pop ebx
    leave
    ret
