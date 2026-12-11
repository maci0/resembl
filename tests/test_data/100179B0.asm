; ---- 100179B0 ----
?_2693:
    mov ecx, dword [esp+4H]
    mov edx, dword [?_5668]
    add edx, ecx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    xor ecx, ecx
    lea eax, [eax+eax*2]
    mov cl, byte [edx+eax*4]
    mov eax, ecx
    dec eax
    cmp eax, 32
    ja ?_2703
    xor edx, edx
    mov dl, byte [?_2705+eax]
    jmp near [?_2704+edx*4]
?_2694: mov eax, 2
    ret
?_2695: mov eax, 7
    ret
?_2696: mov eax, 8
    ret
?_2697: mov eax, 1
    ret
?_2698: mov eax, 3
    ret
?_2699: mov eax, 4
    ret
?_2700: mov eax, 5
    ret
?_2701: mov eax, 6
    ret
?_2702: mov eax, 9
    ret
