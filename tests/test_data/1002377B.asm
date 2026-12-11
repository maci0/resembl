; ---- 1002377B ----
?_4871:
    push ebp
    mov ebp, esp
    cmp dword [?_5793], 0
    push ebx
    push esi
    jnz ?_4872
    push dword [ebp+0CH]
    push dword [ebp+8H]
    call ?_3210
    pop ecx
    pop ecx
    jmp ?_4879
?_4872: push 25
    call ?_3610
    mov esi, dword [ebp+8H]
    pop ecx
?_4873: movzx bx, byte [esi]
    test bx, bx
    jz ?_4878
    movzx eax, bl
    test byte [?_5796+eax], 04H
    jz ?_4874
    mov al, byte [esi+1H]
    inc esi
    test al, al
    jz ?_4876
    movzx ecx, bx
    movzx eax, al
    shl ecx, 8
    or ecx, eax
    cmp dword [ebp+0CH], ecx
    jz ?_4877
    jmp ?_4875
?_4874: movzx eax, bx
    cmp dword [ebp+0CH], eax
    jz ?_4878
?_4875: inc esi
    jmp ?_4873
?_4876: push 25
    call ?_3615
    pop ecx
    xor eax, eax
    jmp ?_4879
?_4877: push 25
    call ?_3615
    pop ecx
    lea eax, [esi-1H]
    jmp ?_4879
?_4878: push 25
    call ?_3615
    mov eax, dword [ebp+0CH]
    pop ecx
    movzx ecx, bx
    sub eax, ecx
    neg eax
    sbb eax, eax
    not eax
    and eax, esi
?_4879: pop esi
    pop ebx
    pop ebp
    ret
