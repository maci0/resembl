; ---- 10023211 ----
?_4805:
    push ebp
    mov ebp, esp
    sub esp, 12
    push ebx
    mov ebx, ?_5508
    xor ecx, ecx
    sub ebx, 96
    cmp dword [ebp+0CH], ecx
    jz ?_4811
    jge ?_4806
    mov eax, dword [ebp+0CH]
    mov ebx, ?_5509
    neg eax
    mov dword [ebp+0CH], eax
    sub ebx, 96
?_4806: cmp dword [ebp+10H], ecx
    jnz ?_4807
    mov eax, dword [ebp+8H]
    mov word [eax], cx
?_4807: cmp dword [ebp+0CH], ecx
    jz ?_4811
    push esi
    push edi
?_4808: mov eax, dword [ebp+0CH]
    add ebx, 84
    sar dword [ebp+0CH], 3
    and eax, 07H
    cmp eax, ecx
    jz ?_4810
    lea eax, [eax+eax*2]
    cmp word [ebx+eax*4], -32768
    lea esi, [ebx+eax*4]
    jc ?_4809
    lea edi, [ebp-0CH]
    movsd
    movsd
    movsd
    dec dword [ebp-0AH]
    lea esi, [ebp-0CH]
?_4809: push esi
    push dword [ebp+8H]
    call ?_4781
    pop ecx
    pop ecx
    xor ecx, ecx
?_4810: cmp dword [ebp+0CH], ecx
    jnz ?_4808
    pop edi
    pop esi
?_4811: pop ebx
    leave
    ret
