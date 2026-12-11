; ---- 1000AA33 ----
?_1114: ; Local function
        mov     dword [ebx+91H], edx                    ; 1000AA33 _ 89. 93, 00000091
        mov     dword [ebx+95H], edx                    ; 1000AA39 _ 89. 93, 00000095
        mov     dword [ebp+2641F4H], ebx                ; 1000AA3F _ 89. 9D, 002641F4
        pop     ebp                                     ; 1000AA45 _ 5D
        xor     eax, eax                                ; 1000AA46 _ 33. C0
        pop     ebx                                     ; 1000AA48 _ 5B
        ret                                             ; 1000AA49 _ C3

        nop                                             ; 1000AA4A _ 90
        nop                                             ; 1000AA4B _ 90
        nop                                             ; 1000AA4C _ 90
        nop                                             ; 1000AA4D _ 90
        nop                                             ; 1000AA4E _ 90
        int3                                            ; 1000AA4F _ CC
